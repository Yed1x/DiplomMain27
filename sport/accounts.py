"""Саморегистрация и добор в текущем семестре."""

import re
from collections import defaultdict
from secrets import compare_digest

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone

from .models import Audit, Enrollment, Lesson, Message, Section, Term
from .registry import verified_student
from .services import TIMES, allowed, group_data, groups, require

DEMOS = {"student", "teacher", "admin"}


def demo_allowed(request):
    if not settings.DEMO_ENABLED or request.META.get("REMOTE_ADDR") not in ("127.0.0.1", "::1"):
        return False
    if not request.user.is_authenticated or request.user.username not in DEMOS:
        return False
    # Право показа других кабинетов даёт только вход под паролем администратора.
    key = request.session.get("demo_owner", "")
    if not key:
        return False
    admin = User.objects.filter(username="admin", person__role="admin", is_active=True).first()
    return bool(admin and compare_digest(key, admin.get_session_auth_hash()))


def normalized_login(value):
    name = value.strip().lower()
    require(
        bool(re.fullmatch(r"[a-z][a-z0-9._-]{3,31}", name)),
        "Логин от 4 до 32 символов. Начните с латинской буквы, используйте буквы, цифры и . _ -",
    )
    return name


@transaction.atomic
def create_student(data):
    student = verified_student(data, lock=True)
    username = normalized_login(data["username"])
    name = student.name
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
    cohort = student.cohort
    user.set_password(password)
    try:
        user.save(force_insert=True)
        student.account = user
        student.activation_hash = ""
        student.activation_until = None
        student.save(update_fields=["account", "activation_hash", "activation_until"])
        Audit.objects.create(
            actor=student, action="Активация по реестру", detail=f"{student.number} · {cohort.code}"
        )
        Message.objects.create(
            recipient=student,
            title="Профиль подтверждён",
            body=f"Ваша академическая группа — {cohort.code}. Проверьте расписание и доступные занятия.",
        )
    except IntegrityError as error:
        raise ValueError("Не удалось создать профиль. Проверьте уникальность логина.") from error
    return user


def account_action(request, action, data):
    if action == "welcome":
        return {
            "signedIn": request.user.is_authenticated,
            "demo": demo_allowed(request),
        }
    if action == "logout":
        logout(request)
        return {"ok": True}
    owner = ""
    if action == "demo":
        require(demo_allowed(request))
        owner = request.session["demo_owner"]
        require(data["role"] in DEMOS)
        user = User.objects.get(username=data["role"], person__role=data["role"], is_active=True)
    else:
        require(not request.user.is_authenticated, "Сначала выйдите из текущей учётной записи")
        scope = "signin" if action == "signin" else "activation"
        key = "accounts:" + scope + ":" + request.META.get("REMOTE_ADDR", "local")
        cache.add(key, 0, 60)
        require(cache.incr(key) <= 15, "Слишком много попыток. Повторите через минуту.")
        if action == "verify-ticket":
            student = verified_student(data)
            return {"name": student.name, "cohort": student.cohort.code, "number": student.number}
        if action == "signup":
            user = create_student(data)
        else:
            username = normalized_login(data["username"])
            require(len(data["password"]) <= 128, "Проверьте логин и пароль")
            user = authenticate(request, username=username, password=data["password"])
            require(
                user is not None and hasattr(user, "person"),
                "Проверьте логин и пароль",
            )
            if user.username == "admin" and user.person.role == "admin":
                owner = user.get_session_auth_hash()
        cache.delete(key)
    login(request, user)
    if owner:
        request.session["demo_owner"] = owner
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
