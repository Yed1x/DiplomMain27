from collections import Counter, defaultdict
from datetime import datetime, timedelta
from random import Random

from django.db.models import Count, Q, F
from django.utils import timezone

from .allocation import allocate, sequential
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

TIMES = ["09:00", "10:40", "12:30", "14:10", "15:50"]
DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб"]
PRESENT = ["late", "present"]


def require(ok, message="Недостаточно прав"):
    if not ok:
        raise ValueError(message)


def person_data(p):
    return dict(
        id=p.pk,
        name=p.name,
        role=p.role,
        number=p.number,
        cohort=p.cohort.code if p.cohort_id else "",
        adapted=p.adapted,
    )


def groups():
    return Section.objects.select_related("teacher", "course", "room", "term")


def slots_text(g):
    return " · ".join(f"{DAYS[s // 5]} {TIMES[s % 5]}" for s in g.slots)


def group_data(g):
    return dict(
        id=g.pk,
        code=g.code,
        title=g.course.title,
        course=g.course_id,
        teacher=g.teacher.name,
        teacherId=g.teacher_id,
        room=g.room.name,
        roomId=g.room_id,
        slots=g.slots,
        times=slots_text(g),
        capacity=g.capacity,
        term=g.term_id,
        opened=g.opened,
        icon=g.course.icon,
    )


def lessons(qs):
    return [
        dict(
            id=lesson.id,
            day=lesson.day,
            time=TIMES[lesson.pair],
            pair=lesson.pair,
            until=(datetime.strptime(TIMES[lesson.pair], "%H:%M") + timedelta(minutes=90)).strftime(
                "%H:%M"
            ),
            topic=lesson.topic,
            cancelled=lesson.cancelled,
            venue=lesson.room.name,
            group=lesson.section_id,
            title=lesson.section.course.title,
            code=lesson.section.code,
            icon=lesson.section.course.icon,
            teacher=lesson.section.teacher.name,
        )
        for lesson in qs.select_related("room", "section__course", "section__teacher").order_by(
            "day", "pair", "pk"
        )
    ]


def blocked(g, adapted, slots):
    if not g.opened:
        return "Набор закрыт"
    if adapted and not g.course.adaptive:
        return "Нужна адаптивная группа"
    if slots.intersection(g.slots):
        return "Совпадает с парами"
    return ""


def allowed(p, term):
    return set(Block.objects.filter(term=term, cohort=p.cohort).values_list("slot", flat=True))


def snapshot(term):
    all_groups = {g.id: g for g in groups().filter(term=term).order_by("pk")}
    slots = defaultdict(set)
    for c, x in Block.objects.filter(term=term).values_list("cohort_id", "slot"):
        slots[c].add(x)
    rows = (
        Preference.objects.filter(application__term=term)
        .order_by("application__student_id", "rank")
        .values_list(
            "application__student_id",
            "application__student__adapted",
            "application__student__cohort_id",
            "section_id",
            "rank",
        )
    )
    requests, rejected = {}, []
    for s, a, c, g, r in rows:
        requests.setdefault(str(s), [])
        why = blocked(all_groups[g], a, slots[c])
        if why:
            rejected.append([s, g, r, why])
        else:
            requests[str(s)].append([str(g), r])
    return dict(
        requests=requests,
        limits={str(g): obj.capacity for g, obj in all_groups.items() if obj.opened},
        rejected=rejected,
        seed=term.seed,
    )


def calculate(term):
    data = snapshot(term)
    require(data["requests"], "Нет заявок для расчёта")
    matches = allocate(data["requests"], data["limits"], data["seed"])
    order = sorted(data["requests"])
    Random(data["seed"]).shuffle(order)
    baseline = sequential(data["requests"], data["limits"], order)
    ranks = Counter(v[1] for v in matches.values())
    stats = dict(
        total=len(data["requests"]),
        valid=sum(bool(r) for r in data["requests"].values()),
        enrolled=len(matches),
        ranks=[ranks[i] for i in [1, 2, 3]],
        excluded=len(data["rejected"]),
        baseline=len(baseline),
        baseline_first=sum(rank == 1 for g, rank in baseline.values()),
    )
    return Run.objects.create(term=term, snapshot=data, matches=matches, stats=stats)


def publish(term, run):
    require(
        run.snapshot == snapshot(term),
        "Состав заявок или условия изменились. Выполните расчёт ещё раз.",
    )
    lookup = {str(g.pk): g for g in groups().filter(term=term)}
    entries, messages = [], []
    for s, opts in run.snapshot["requests"].items():
        if s in run.matches:
            gid, rank = run.matches[s]
            g = lookup[gid]
            entries.append(Enrollment(student_id=int(s), section=g, term=term))
            text = f"Вы зачислены на курс «{g.course.title}», группа {g.code}. Приоритет {rank}. {slots_text(g)}."
        else:
            text = (
                "Мест по выбранным приоритетам не хватило."
                if opts
                else "Нет доступных вариантов по условиям допуска и расписанию."
            )
            text += " Обратитесь на кафедру для подбора другой группы."
        messages.append(
            Message(recipient_id=int(s), title="Распределение · " + term.title, body=text)
        )
    Enrollment.objects.bulk_create(entries)
    Message.objects.bulk_create(messages)
    term.published = run.published = True
    term.save()
    run.save()


def reports(qs):
    counts = {
        row["lesson__section_id"]: row
        for row in Attendance.objects.filter(lesson__section__in=qs, lesson__cancelled=False)
        .values("lesson__section_id")
        .annotate(total=Count("id"), present=Count("id", filter=Q(status__in=PRESENT)))
    }
    result = []
    for g in qs.annotate(size=Count("members")).order_by("pk"):
        c = counts.get(g.pk, {})
        result.append(
            dict(**group_data(g), size=g.size, total=c.get("total", 0), present=c.get("present", 0))
        )
    return result


def personal_lessons(person):
    return Lesson.objects.filter(
        Q(section__members__starts_on__isnull=True)
        | Q(day__gt=F("section__members__starts_on"))
        | Q(day=F("section__members__starts_on"), pair__gte=F("section__members__first_pair")),
        section__members__student=person,
    )


def view_state(p):
    current, future = Term.objects.order_by("start")
    now = timezone.localtime()
    available = groups().filter(term=future).order_by("pk")
    info = dict(
        me=person_data(p),
        today=now.date(),
        time=now.strftime("%H:%M"),
        current=current.title,
        term=future.title,
        deadline=future.deadline,
        published=future.published,
        seed=future.seed,
        open=not future.published and now.date() <= future.deadline,
        standards=list(Standard.objects.values()),
        courses=list(Course.objects.order_by("id").values()),
        messages=[
            dict(
                id=m.pk,
                title=m.title,
                body=m.body,
                read=m.read,
                sender=m.sender.name if m.sender else "Кафедра",
                created=timezone.localtime(m.created).strftime("%d.%m · %H:%M"),
            )
            for m in p.inbox.select_related("sender").order_by("-id")[:100]
        ],
    )
    if p.role == "student":
        blocks = allowed(p, future)
        info["catalog"] = [
            dict(
                **group_data(g), reason=blocked(g, p.adapted, blocks), demand=g.demand, size=g.size
            )
            for g in available.annotate(
                demand=Count("preference", filter=Q(preference__rank=1), distinct=True),
                size=Count("members", distinct=True),
            )
        ]
        info["choices"] = list(
            Preference.objects.filter(application__student=p, application__term=future)
            .order_by("rank")
            .values_list("section_id", flat=True)
        )
        info["enrolled"] = (
            Enrollment.objects.filter(student=p, term=future)
            .values_list("section_id", flat=True)
            .first()
        )
        info["mine"] = [group_data(g) for g in groups().filter(members__student=p, term=current)]
        active = personal_lessons(p)
        info["lessons"] = lessons(active)
        info["marks"] = dict(
            Attendance.objects.filter(student=p, lesson__section__term=current).values_list(
                "lesson_id", "status"
            )
        )
        info["results"] = list(
            Result.objects.filter(student=p, lesson__section__term=current)
            .order_by("lesson__day")
            .values("standard_id", "value", "lesson__day")
        )
    else:
        qs = groups().filter(term=current)
        if p.role == "teacher":
            qs = qs.filter(teacher=p)
            info["lessons"] = lessons(Lesson.objects.filter(section__in=qs))
        else:
            info.update(
                total=Person.objects.filter(role="student").count(),
                applications=Application.objects.filter(term=future).count(),
                attendance=Attendance.objects.count(),
                results=Result.objects.count(),
                teachers=Person.objects.filter(role="teacher").count(),
                rooms=list(Room.objects.values()),
                cohorts=list(Cohort.objects.values("id", "code")),
                coaches=list(Person.objects.filter(role="teacher").values("id", "name", "number")),
                catalog=[
                    dict(**group_data(g), demand=g.demand, size=g.size)
                    for g in available.annotate(
                        demand=Count("preference", filter=Q(preference__rank=1), distinct=True),
                        size=Count("members", distinct=True),
                    )
                ],
                run=Run.objects.filter(term=future)
                .order_by("-pk")
                .values("id", "stats", "published")
                .first(),
                audit=list(
                    Audit.objects.order_by("-id").values(
                        "actor__name", "action", "detail", "created"
                    )[:100]
                ),
            )
        info["groups"] = reports(qs)
    return info
