import csv
import io
import json
import math
from datetime import date, timedelta

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from .allocation import example
from .accounts import account_action, demo_allowed, open_sections, join_section
from .registry import activation_state, manage_code, ticket_number
from .experiments import lab_request
from .planner import planner_request
from .followup import followup_request
from .management.commands.seed import schedule
from .models import (
    Application,
    Attendance,
    Audit,
    Block,
    Cohort,
    Course,
    Enrollment,
    Lesson,
    Message,
    Person,
    Preference,
    Result,
    Room,
    Run,
    Section,
    Standard,
    Term,
)
from .services import (
    PRESENT,
    TIMES,
    allowed,
    blocked,
    calculate,
    group_data,
    groups,
    lessons,
    person_data,
    publish,
    reports,
    require,
    slots_text,
    view_state,
)


@ensure_csrf_cookie
def home(request):
    return render(request, "index.html")


def field(data, key, limit=120):
    value = data[key].strip()
    require(0 < len(value) <= limit, f"Заполните поле, не более {limit} символов")
    return value


def audit(p, action, detail):
    Audit.objects.create(actor=p, action=action, detail=detail)


def inform(g, title, text, sender=None):
    Message.objects.bulk_create(
        [
            Message(recipient_id=i, title=title, body=text, sender=sender)
            for i in g.members.values_list("student_id", flat=True)
        ]
    )


def apply(p, data, term):
    require(p.role == "student")
    require(not term.published and timezone.localdate() <= term.deadline, "Приём заявок завершён")
    ids = list(map(int, data["choices"]))
    require(len(ids) == len(set(ids)) <= 3, "Можно выбрать до трёх разных групп")
    app, _ = Application.objects.get_or_create(student=p, term=term)
    old = list(app.choices.order_by("rank").values_list("section__code", flat=True))
    app.choices.all().delete()
    blocks = allowed(p, term)
    codes = []
    for r, i in enumerate(ids, 1):
        g = groups().get(pk=i, term=term)
        reason = blocked(g, p.adapted, blocks)
        require(not reason, reason)
        Preference.objects.create(application=app, section=g, rank=r)
        codes.append(g.code)
    if ids:
        app.save()
    else:
        app.delete()
    title = "Заявка принята" if ids else "Заявка отозвана"
    audit(p, title, f"{old} → {codes}")
    Message.objects.create(
        recipient=p, title=title, body=term.title + " · " + (", ".join(codes) or "Выбор отменён")
    )


def register(p, data, action):
    require(p.role == "teacher")
    lesson = Lesson.objects.select_for_update().get(pk=data["id"], section__teacher=p)
    students = (
        Person.objects.filter(
            Q(enrollment__starts_on__isnull=True)
            | Q(enrollment__starts_on__lt=lesson.day)
            | Q(enrollment__starts_on=lesson.day, enrollment__first_pair__lte=lesson.pair),
            enrollment__section=lesson.section,
        )
        .select_related("cohort")
        .order_by("name", "number")
    )
    editable = not lesson.cancelled and lesson.day <= timezone.localdate()
    if action == "journal":
        return dict(
            roster=[person_data(x) for x in students],
            editable=editable,
            marks=dict(lesson.marks.values_list("student_id", "status")),
            scores=list(lesson.result_set.values("student_id", "standard_id", "value")),
        )
    require(editable, "Журнал доступен с даты занятия, если оно не отменено")
    roster = {x.pk for x in students}
    marks = {int(k): v for k, v in data["marks"].items()}
    require(
        marks.keys() == roster
        and all(v in ["present", "late", "absent", "excused"] for v in marks.values()),
        "Отметьте всех студентов",
    )
    previous = dict(lesson.marks.values_list("student_id", "status"))
    changes = {s: [previous.get(s), v] for s, v in marks.items() if previous.get(s) != v}
    for s, (_, v) in changes.items():
        Attendance.objects.update_or_create(lesson=lesson, student_id=s, defaults={"status": v})
    corrections = []
    for key, vals in data["scores"].items():
        standard = Standard.objects.get(pk=int(key))
        for s, value in vals.items():
            require(int(s) in roster)
            if value in ("", None):
                result = Result.objects.filter(
                    lesson=lesson, student_id=s, standard=standard
                ).first()
                if result:
                    require(data.get("confirmClear") is True, "Подтвердите снятие результата")
                    corrections.append(f"{s} · {standard.name} · снят результат {result.value:g}")
                    result.delete()
                continue
            value = float(value)
            require(math.isfinite(value) and 0 < value <= 9999, "Проверьте результаты упражнений")
            result, created = Result.objects.get_or_create(
                lesson=lesson, student_id=s, standard=standard, defaults={"value": value}
            )
            if created or result.value != value:
                require(
                    marks[int(s)] in PRESENT, "Результат можно поставить только присутствующему"
                )
                previous_value = "—" if created else f"{result.value:g}"
                corrections.append(f"{s} · {standard.name} · {previous_value} → {value:g}")
                result.value = value
                result.save()
                Message.objects.create(
                    recipient_id=s,
                    title="Новый результат",
                    body=f"{standard.name} · {value:g} {standard.unit}",
                )
    absent = [s for s, v in marks.items() if v not in PRESENT]
    require(
        not lesson.result_set.filter(student_id__in=absent).exists(),
        "У отсутствующего студента есть результат. Очистите его упражнения или измените отметку.",
    )
    audit(
        p,
        "Электронный журнал",
        f"{lesson.section.code}, {lesson.day} · отметки {changes} · результаты {corrections}",
    )
    return {}


def manage_lesson(p, data):
    require(p.role in ("teacher", "admin"))
    lesson = Lesson.objects.select_for_update().get(pk=data["id"])
    g = lesson.section
    require(p.role == "admin" or g.teacher_id == p.pk)
    require(
        lesson.day >= timezone.localdate() and not lesson.marks.exists(),
        "Занятие уже прошло или имеет отметки",
    )
    before = f"{lesson.day} {TIMES[lesson.pair]} {lesson.room.name}"
    if data.get("cancel"):
        lesson.cancelled = True
        title = "Занятие отменено"
    else:
        day = date.fromisoformat(data["day"])
        pair = int(data["pair"])
        require(
            day >= max(timezone.localdate(), g.term.start)
            and day < g.term.start + timedelta(weeks=16)
            and day.weekday() < 6
            and 0 <= pair < 5,
            "Выберите учебный день текущего семестра",
        )
        room = Room.objects.get(pk=data.get("room") or lesson.room_id)
        require(room.capacity >= g.capacity, "Недостаточная вместимость зала")
        conflict = Lesson.objects.filter(day=day, pair=pair, cancelled=False).exclude(pk=lesson.pk)
        require(
            not conflict.filter(Q(room=room) | Q(section__teacher=g.teacher)).exists(),
            "Зал или преподаватель занят",
        )
        require(
            not Block.objects.filter(
                term=g.term, slot=day.weekday() * 5 + pair, cohort__person__enrollment__section=g
            ).exists(),
            "В это время у группы обязательные пары",
        )
        lesson.day, lesson.pair, lesson.room, lesson.cancelled = day, pair, room, False
        lesson.topic = field(data, "topic")
        title = "Расписание изменено"
    lesson.save()
    detail = f"{g.code} · {before}" + (
        ""
        if lesson.cancelled
        else f" → {lesson.day} {TIMES[lesson.pair]} {lesson.room.name}, {lesson.topic}"
    )
    inform(g, title, detail)
    audit(p, title, detail)


def edit_group(p, data, term):
    require(not term.published, "Списки уже опубликованы")
    cap = int(data["capacity"])
    if data.get("id"):
        g = groups().get(term=term, pk=data["id"])
        detail = f"{g.code} · лимит {g.capacity} → {cap}, набор {g.opened} → {data['opened']}"
        g.opened = bool(data["opened"])
        g.capacity = cap
        require(1 <= cap <= g.room.capacity, "Лимит вне вместимости зала")
        g.save()
    else:
        course = Course.objects.get(pk=data["course"])
        room = Room.objects.get(pk=data["room"])
        teacher = Person.objects.get(pk=data["teacher"], role="teacher")
        slot = int(data["slot"])
        require(1 <= cap <= room.capacity and 0 <= slot < 15, "Проверьте слот и лимит зала")
        for other in Section.objects.filter(term=term).filter(Q(teacher=teacher) | Q(room=room)):
            require(slot not in other.slots, "Зал или преподаватель занят")
        g = Section.objects.create(
            term=term,
            teacher=teacher,
            room=room,
            capacity=cap,
            slots=[slot, slot + 15],
            course=course,
            code=field(data, "code", 24),
        )
        Lesson.objects.bulk_create(list(schedule(g)))
        detail = f"Новая группа {g.code} · {slots_text(g)} · {cap} мест"
    audit(p, "Настройки группы", detail)


def distribution(p, action, data, term):
    if action == "preview":
        require(not term.published, "Списки опубликованы")
        run = calculate(term)
        audit(
            p, "Предварительное распределение", f"Расчёт № {run.id} · {run.stats['enrolled']} мест"
        )
    elif action == "publish":
        require(not term.published, "Списки уже опубликованы")
        run = Run.objects.get(pk=data["id"], term=term)
        publish(term, run)
        audit(p, "Публикация списков", f"Расчёт № {run.id} · {term.title}")
    elif action == "transfer":
        require(term.published, "Сначала опубликуйте списки")
        student = Person.objects.get(number__iexact=data["number"].strip(), role="student")
        g = groups().get(term=term, pk=data["group"])
        reason = blocked(g, student.adapted, allowed(student, term))
        require(not reason, reason)
        require(g.members.count() < g.capacity, "В группе нет мест")
        entry = Enrollment.objects.filter(term=term, student=student).first()
        before = entry.section.code if entry else "без места"
        require(before != g.code, "Студент уже в этой группе")
        why = field(data, "reason", 300)
        Enrollment.objects.update_or_create(student=student, term=term, defaults={"section": g})
        audit(p, "Корректировка", f"{student.number} · {before} → {g.code} · {why}")
        Message.objects.create(
            recipient=student, title="Изменение группы", body=f"{before} → {g.code}. {why}"
        )
    elif action == "group":
        edit_group(p, data, term)
    elif action == "course":
        c = Course.objects.get(pk=data["id"]) if data.get("id") else Course(icon="activity")
        c.title = field(data, "title", 80)
        c.description = field(data, "description", 700)
        c.level = field(data, "level", 32)
        c.adaptive = bool(data["adaptive"])
        c.save()
        audit(p, "Карточка курса", c.title)
    else:
        raise ValueError("Команда не найдена")


def import_roster(p, text):
    rows = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), delimiter=";")
    require(
        rows.fieldnames == ["number", "name", "cohort", "adapted"],
        "Скачайте шаблон и сохраните заголовок",
    )
    cohorts = {c.code: c for c in Cohort.objects.all()}
    existing = {n.upper() for n in Person.objects.values_list("number", flat=True)}
    people = []
    for i, row in enumerate(rows, 2):
        require(i <= 2001, "Не более 2 000 строк в одном файле")
        require(None not in row and None not in row.values(), f"Строка {i} · нужны четыре поля")
        number, name, cohort, adapted = [v.strip() for v in row.values()]
        number = ticket_number(number)
        require(number, f"Строка {i} · некорректный номер")
        require(number not in existing, f"Строка {i} · повторный номер билета")
        require(2 <= len(name) <= 120 and name[0].isalpha(), f"Строка {i} · проверьте имя")
        require(cohort in cohorts, f"Строка {i} · группа не найдена")
        require(adapted in ("0", "1"), f"Строка {i} · допуск 0 или 1")
        people.append(
            Person(
                role="student",
                name=name,
                number=number,
                cohort=cohorts[cohort],
                adapted=adapted == "1",
            )
        )
        existing.add(number)
    require(people, "В файле нет студентов")
    Person.objects.bulk_create(people)
    audit(p, "Импорт студентов", f"Добавлено записей · {len(people)}")
    return {"added": len(people)}


def dispatch(p, action, data):
    if action == "read":
        messages = p.inbox.all()
        if data.get("id"):
            messages = messages.filter(pk=data["id"])
        messages.update(read=True)
    elif action in ["journal", "save"]:
        return register(p, data, action)
    elif action == "lesson":
        manage_lesson(p, data)
    elif action == "send":
        g = groups().get(pk=data["group"])
        text = field(data, "body", 1000)
        if p.role == "student":
            require(g.members.filter(student=p).exists())
            Message.objects.create(
                sender=p, recipient=g.teacher, title=g.code + " · " + p.name, body=text
            )
        else:
            require(p.role == "admin" or g.teacher_id == p.id)
            require(g.members.exists(), "Нет зачисленных студентов")
            inform(g, g.course.title + " · " + g.code, text, p)
            audit(p, "Сообщение группе", g.code)
    elif action == "schedule":
        require(p.role == "admin")
        return {"lessons": lessons(Lesson.objects.filter(section_id=data["group"]))}
    elif action == "example":
        require(p.role == "admin")
        return example()
    elif action == "database":
        require(p.role == "admin")
        models = list(Person._meta.app_config.get_models())
        tables = []
        for model in models:
            columns = []
            for f in model._meta.fields:
                target = f.related_model._meta.db_table if f.is_relation else ""
                columns.append([f.column, f.get_internal_type(), target, f.primary_key])
            tables.append(
                dict(name=model._meta.db_table, count=model.objects.count(), fields=columns)
            )
        return {"tables": tables, "engine": settings.DATABASES["default"]["ENGINE"].split(".")[-1]}
    elif action == "import":
        require(p.role == "admin")
        return import_roster(p, data["text"])
    elif action == "eligible":
        require(p.role == "admin")
        student = Person.objects.filter(
            role="student", number__iexact=data["number"].strip()
        ).first()
        require(student is not None, "Студент с таким номером не найден")
        term = Term.objects.order_by("start").last()
        blocks = allowed(student, term)
        current = Enrollment.objects.filter(term=term, student=student).first()
        options = [
            group_data(g)
            for g in groups().filter(term=term).annotate(size=Count("members"))
            if g.size < g.capacity
            and not blocked(g, student.adapted, blocks)
            and (not current or current.section_id != g.pk)
        ]
        return dict(
            options=options,
            name=student.name,
            current=current.section.code if current else "без места",
        )
    elif action in ("issue-code", "revoke-code"):
        return manage_code(p, data["id"], revoke=action == "revoke-code")
    elif action == "students":
        require(p.role == "admin")
        query = data.get("query", "").strip().casefold()
        current, future = Term.objects.order_by("start")
        active = dict(
            Enrollment.objects.filter(term=current).values_list("student_id", "section__code")
        )
        lookup = {
            e.student_id: e.section.code
            for e in Enrollment.objects.select_related("section").filter(term=future)
        }
        apps = set(Application.objects.filter(term=future).values_list("student_id", flat=True))
        items = [
            dict(
                **person_data(s),
                activation=activation_state(s),
                active=active.get(s.id),
                group=lookup.get(s.id),
                applied=s.id in apps,
            )
            for s in Person.objects.filter(role="student")
            .select_related("cohort")
            .order_by("number")
            if query
            in f"{s.name} {s.number} {s.cohort.code if s.cohort_id else ''} {active.get(s.id, '')}".casefold()
        ]
        offset = max(0, int(data.get("offset", 0)))
        return {"items": items[offset : offset + 40], "count": len(items)}
    else:
        term = Term.objects.select_for_update().order_by("start").last()
        if action == "apply":
            apply(p, data, term)
        else:
            require(p.role == "admin")
            distribution(p, action, data, term)
    return {}


@never_cache
@require_POST
def api(request, action):
    try:
        data = json.loads(request.body)
        if action in ("demo", "welcome", "verify-ticket", "signup", "signin", "logout"):
            return JsonResponse(account_action(request, action, data))
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Войдите в личный кабинет"}, status=401)
        p = request.user.person
        if action == "state":
            return JsonResponse(
                {
                    **view_state(p),
                    "demo": demo_allowed(request),
                    "username": request.user.username,
                }
            )
        if action == "open-sections":
            return JsonResponse(open_sections(p))
        if action == "join-section":
            return JsonResponse(join_section(p, data["id"]))
        if action.startswith("planner-"):
            return JsonResponse(planner_request(p, action, data))
        if action.startswith("study-"):
            return JsonResponse(lab_request(p, action, data))
        if action.startswith(("task-", "monitor-")):
            return JsonResponse(followup_request(p, action, data))
        with transaction.atomic():
            return JsonResponse(dispatch(p, action, data))
    except IntegrityError:
        return JsonResponse(
            {"error": "Конфликт данных. Проверьте код, название и бронирование."}, status=409
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        ObjectDoesNotExist,
        AttributeError,
        OverflowError,
    ) as e:
        msg = (
            str(e)
            if isinstance(e, ValueError) and any("А" <= c <= "я" for c in str(e))
            else "Проверьте поля и обновите страницу"
        )
        return JsonResponse({"error": msg}, status=400)


def download(request, kind):
    if not request.user.is_authenticated or request.user.person.role == "student":
        return HttpResponse(status=403)
    p = request.user.person
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{kind}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")

    def row(*values):
        writer.writerow(
            [
                "'" + v
                if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r"))
                else v
                for v in values
            ]
        )

    qs = groups().filter(term=Term.objects.first())
    if p.role == "teacher":
        qs = qs.filter(teacher=p)
    if kind == "report":
        row(
            "Курс",
            "Группа",
            "Преподаватель",
            "Студентов",
            "Мест",
            "Посещено",
            "Отметок",
            "Посещаемость, %",
        )
        for g in reports(qs):
            row(
                g["title"],
                g["code"],
                g["teacher"],
                g["size"],
                g["capacity"],
                g["present"],
                g["total"],
                round(100 * g["present"] / g["total"], 1) if g["total"] else "",
            )
    elif kind == "attendance":
        row("Группа", "Дата", "Билет", "ФИО", "Отметка")
        for g, d, n, s, m in (
            Attendance.objects.filter(lesson__section__in=qs)
            .values_list(
                "lesson__section__code", "lesson__day", "student__number", "student__name", "status"
            )
            .iterator()
        ):
            row(
                g,
                d,
                n,
                s,
                dict(present="Был", absent="Пропуск", late="Опоздание", excused="Уважительная")[m],
            )
    elif kind == "results":
        row("Группа", "Дата", "Билет", "ФИО", "Упражнение", "Значение", "Единица", "Ориентир")
        for item in (
            Result.objects.filter(lesson__section__in=qs)
            .values_list(
                "lesson__section__code",
                "lesson__day",
                "student__number",
                "student__name",
                "standard__name",
                "value",
                "standard__unit",
                "standard__target",
            )
            .iterator()
        ):
            row(*item)
    elif kind == "allocation" and p.role == "admin":
        run = Run.objects.order_by("-pk").first()
        if not run:
            return HttpResponse(status=404)
        codes = {str(g.pk): g.code for g in Section.objects.filter(term=run.term)}
        row("Билет", "ФИО", "Группа", "Приоритет", "Статус", "Жеребьёвка")
        for s in Person.objects.filter(role="student").order_by("number"):
            k = str(s.pk)
            if k in run.snapshot["requests"]:
                group, r = run.matches.get(k, (None, ""))
                row(
                    s.number,
                    s.name,
                    codes.get(group, ""),
                    r,
                    "Назначен"
                    if group
                    else ("Нет мест" if run.snapshot["requests"][k] else "Нет допустимых групп"),
                    run.snapshot["seed"],
                )
    else:
        return HttpResponse(status=404)
    return response
