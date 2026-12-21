"""Саморегистрация и добор в текущем семестре."""

import re
from collections import defaultdict
from secrets import token_hex

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone

from .models import Audit, Cohort, Enrollment, Lesson, Message, Person, Section, Term
from .services import TIMES, allowed, group_data, groups, require

DEMOS = {"student", "teacher", "admin"}


def demo_allowed(request):
    return settings.DEMO_ENABLED and request.META.get("REMOTE_ADDR") in ("127.0.0.1", "::1")


def is_demo(user):
    return user.username in DEMOS and not user.has_usable_password()


def normalized_login(value):
    name = value.strip().lower()
    require(
        bool(re.fullmatch(r"[a-z][a-z0-9._-]{3,31}", name)),
        "Логин от 4 до 32 символов. Начните с латинской буквы, используйте буквы, цифры и . _ -",
    )
    return name


def create_student(data):
    username = normalized_login(data["username"])
    name = " ".join(data["name"].split())
    require(
        3 <= len(name) <= 120
        and len(name.split()) >= 2
        and all(c.isalpha() or c in " -'’" for c in name)
        and all(any(c.isalpha() for c in part) for part in name.split()),
        "Укажите имя и фамилию буквами через пробел",
    )
    password = data["password"]
    require(password == data["repeat"], "Пароли не совпадают")
    require(
        isinstance(password, str) and 10 <= len(password) <= 128,
        "Длина пароля от 10 до 128 символов",
    )
    require(
        username not in DEMOS and not User.objects.filter(username__iexact=username).exists(),
        "Этот логин занят. Выберите другой.",
    )
    user = User(username=username, first_name=name.split()[0], last_name=name.split()[-1])
    try:
        validate_password(password, user)
    except ValidationError as error:
        raise ValueError(
            "Выберите менее предсказуемый пароль, отличный от имени и логина."
        ) from error
    cohort = Cohort.objects.filter(pk=int(data["cohort"])).first()
    require(cohort is not None, "Выберите академическую группу из списка")
    user.set_password(password)
    try:
        with transaction.atomic():
            user.save(force_insert=True)
            student = Person.objects.create(
                account=user,
                role="student",
                name=name,
                cohort=cohort,
                number="REG-" + token_hex(5).upper(),
                adapted=data.get("adapted") is True,
            )
            Audit.objects.create(
                actor=student, action="Саморегистрация", detail=f"{student.number} · {cohort.code}"
            )
            Message.objects.create(
                recipient=student,
                title="Профиль создан",
                body=f"Ваша академическая группа — {cohort.code}. Выберите спортивную группу в разделе «Доступные занятия».",
            )
    except IntegrityError as error:
        raise ValueError("Не удалось создать профиль. Проверьте уникальность логина.") from error
    return user


def account_action(request, action, data):
    if action == "welcome":
        return {
            "signedIn": request.user.is_authenticated,
            "demo": demo_allowed(request),
            "cohorts": list(
                Cohort.objects.order_by("code").values("id", "code", "year", "faculty__title")
            ),
        }
    if action == "logout":
        logout(request)
        return {"ok": True}
    if action == "demo":
        require(
            demo_allowed(request) and (not request.user.is_authenticated or is_demo(request.user))
        )
        require(data["role"] in DEMOS)
        user = User.objects.get(username=data["role"], is_active=True)
        require(is_demo(user))
    else:
        require(not request.user.is_authenticated, "Сначала выйдите из текущей учётной записи")
        key = "accounts:" + action + ":" + request.META.get("REMOTE_ADDR", "local")
        require(cache.get(key, 0) < 15, "Слишком много попыток. Повторите через минуту.")
        cache.add(key, 0, 60)
        cache.incr(key)
        if action == "signup":
            user = create_student(data)
        else:
            username = normalized_login(data["username"])
            require(len(data["password"]) <= 128, "Проверьте логин и пароль")
            user = authenticate(request, username=username, password=data["password"])
            require(
                user is not None and hasattr(user, "person") and not is_demo(user),
                "Проверьте логин и пароль",
            )
            cache.delete(key)
    login(request, user)
    return {"ok": True}


def upcoming_lessons(term, now, group_id=None):
    query = Lesson.objects.filter(section__term=term, cancelled=False, day__gte=now.date())
    if group_id is not None:
        query = query.filter(section_id=group_id)
    rows = defaultdict(list)
    for lesson in query.select_related("room").order_by("day", "pair", "pk"):
        if lesson.day == now.date() and TIMES[lesson.pair] <= now.strftime("%H:%M"):
            continue
        rows[lesson.section_id].append(lesson)
    return rows


def unavailable(student, group, series, fixed, count):
    if not group.opened:
        return "Запись закрыта"
    if student.adapted and not group.course.adaptive:
        return "Нужна адаптивная группа"
    if not series:
        return "Нет предстоящих занятий"
    if count >= group.capacity:
        return "Нет свободных мест"
    if any(item.day.weekday() * 5 + item.pair in fixed for item in series):
        return "Занятия совпадают с обязательными парами"
    return ""


def open_sections(student):
    require(student.role == "student")
    term = Term.objects.order_by("start").first()
    now = timezone.localtime()
    current = Enrollment.objects.filter(term=term, student=student).first()
    lessons = upcoming_lessons(term, now)
    fixed = allowed(student, term)
    available = []
    excluded = defaultdict(int)
    query = groups().filter(term=term).annotate(size=Count("members"))
    if current:
        query = query.filter(pk=current.section_id)
    for group in query.order_by("code"):
        upcoming = lessons[group.pk]
        reason = unavailable(student, group, upcoming, fixed, group.size)
        if reason and not current:
            excluded[reason] += 1
            continue
        available.append(
            {
                **group_data(group),
                "free": max(0, group.capacity - group.size),
                "remaining": len(upcoming),
                "next": [
                    dict(
                        day=lesson.day,
                        time=TIMES[lesson.pair],
                        room=lesson.room.name,
                        topic=lesson.topic,
                    )
                    for lesson in upcoming[:3]
                ],
            }
        )
    available.sort(
        key=lambda g: (g["next"][0]["day"], g["next"][0]["time"], g["code"])
        if g["next"]
        else (term.start, "", "")
    )
    return {
        "groups": available,
        "excluded": dict(excluded),
        "current": current.section_id if current else None,
    }


@transaction.atomic
def join_section(student, group_id):
    require(student.role == "student")
    term = Term.objects.select_for_update().order_by("start").first()
    group = (
        Section.objects.select_for_update()
        .select_related("course", "teacher", "room")
        .get(term=term, pk=group_id)
    )
    existing = Enrollment.objects.filter(student=student, term=term).first()
    if existing:
        require(existing.section_id == group.pk, "Вы уже зачислены в другую группу этого семестра")
        return {"ok": True, "code": group.code}
    series = upcoming_lessons(term, timezone.localtime(), group.pk)[group.pk]
    reason = unavailable(student, group, series, allowed(student, term), group.members.count())
    require(not reason, reason)
    first = series[0]
    Enrollment.objects.create(
        student=student, term=term, section=group, starts_on=first.day, first_pair=first.pair
    )
    Message.objects.create(
        recipient=student,
        title="Вы зачислены в группу " + group.code,
        body=f"{group.course.title}. Первое занятие {first.day:%d.%m} в {TIMES[first.pair]}, {first.room.name}.",
    )
    Message.objects.create(
        recipient=group.teacher,
        title="Новый студент · " + group.code,
        body=f"{student.name} · {student.number}. В журнале с {first.day:%d.%m.%Y}.",
    )
    Audit.objects.create(
        actor=student,
        action="Запись на свободное место",
        detail=f"{student.number} · {group.code} · {term.title}",
    )
    return {"ok": True, "code": group.code}
