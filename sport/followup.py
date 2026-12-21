"""Сопровождение студентов. Задания не заменяют фактическую посещаемость."""

from collections import Counter, defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from .models import (
    Attendance,
    Audit,
    Enrollment,
    Lesson,
    Message,
    Result,
    Section,
    StudyTask,
    TaskEvent,
    Term,
)
from .services import PRESENT, TIMES, require

State = StudyTask.State
FINISHED = {State.DONE, State.CANCELLED}
TRANSITIONS = {
    "submit": ("student", {State.OPEN, State.REVISE}, State.SUBMITTED),
    "accept": ("teacher", {State.SUBMITTED}, State.DONE),
    "revise": ("teacher", {State.SUBMITTED}, State.REVISE),
    "cancel": ("teacher", {State.OPEN, State.SUBMITTED, State.REVISE}, State.CANCELLED),
}
LABELS = {
    "create": "Выдано задание",
    "submit": "Работа отправлена",
    "accept": "Работа принята",
    "revise": "Требуется доработка",
    "cancel": "Задание отменено",
    "extend": "Срок продлён",
    "comment": "Новый комментарий",
}


def text_value(value, limit):
    require(isinstance(value, str), "Нужен текст")
    text = value.strip()
    require(1 <= len(text) <= limit, f"Укажите текст до {limit} символов")
    return text


def validate_deadline(value):
    deadline = date.fromisoformat(value)
    today = timezone.localdate()
    require(
        today <= deadline <= today + timedelta(days=120),
        "Срок должен быть в пределах ближайших 120 дней",
    )
    return deadline


def visible_tasks(actor):
    tasks = StudyTask.objects.all()
    if actor.role == "student":
        return tasks.filter(student=actor)
    if actor.role == "teacher":
        return tasks.filter(section__teacher=actor)
    require(actor.role == "admin")
    return tasks


def task_summary(task):
    return {
        "id": task.pk,
        "student": task.student.name,
        "number": task.student.number,
        "group": task.section.code,
        "groupId": task.section_id,
        "teacher": task.author.name,
        "course": task.section.course.title,
        "title": task.title,
        "state": task.state,
        "deadline": task.deadline,
        "version": task.version,
        "updated": timezone.localtime(task.updated).strftime("%d.%m.%Y %H:%M"),
        "overdue": task.deadline < timezone.localdate()
        and task.state in (State.OPEN, State.REVISE),
        "lesson": task.lesson.day if task.lesson_id else None,
    }


def task_index(actor):
    visible = (
        visible_tasks(actor)
        .select_related("student", "section__course", "author", "lesson")
        .order_by("-updated")
    )
    rows = [task_summary(t) for t in visible]
    return {
        "items": rows,
        "counts": dict(Counter(t["state"] for t in rows)),
        "late": sum(t["overdue"] for t in rows),
        "states": dict(State.choices),
    }


def task_detail(actor, pk):
    task = (
        visible_tasks(actor)
        .select_related("student", "section__course", "author", "lesson")
        .get(pk=pk)
    )
    timeline = []
    for event in task.events.select_related("actor").order_by("version"):
        timeline.append(
            {
                "version": event.version,
                "action": event.action,
                "label": LABELS[event.action],
                "name": event.actor.name,
                "text": event.text,
                "time": timezone.localtime(event.created).strftime("%d.%m.%Y %H:%M"),
            }
        )
    actions = [
        key
        for key, (role, start, end) in TRANSITIONS.items()
        if actor.role == role and task.state in start
    ]
    if task.state not in FINISHED:
        if actor.role == "teacher":
            actions.append("extend")
        if actor.role in ("teacher", "student"):
            actions.append("comment")
    return {
        "task": task_summary(task),
        "body": task.body,
        "history": timeline,
        "actions": actions,
    }


def record_event(task, actor, action, text):
    TaskEvent.objects.create(task=task, version=task.version, actor=actor, action=action, text=text)
    recipient = task.student if actor.role == "teacher" else task.author
    Message.objects.create(
        sender=actor,
        recipient=recipient,
        title=LABELS[action],
        body=f"{task.section.code} · {task.title}. Срок {task.deadline:%d.%m.%Y}. Откройте раздел «Задания».",
    )
    Audit.objects.create(
        actor=actor,
        action=LABELS[action],
        detail=f"Задание № {task.pk} · версия {task.version} · {task.student.number} · {task.section.code}",
    )


@transaction.atomic
def issue_task(actor, data):
    require(actor.role == "teacher")
    term = Term.objects.order_by("start").first()
    enrollment = Enrollment.objects.select_for_update().get(
        term=term, section_id=data["group"], section__teacher=actor, student_id=data["student"]
    )
    lesson = None
    if data.get("lesson"):
        lesson = Lesson.objects.select_for_update().get(
            pk=data["lesson"],
            section=enrollment.section,
            cancelled=False,
            day__lte=timezone.localdate(),
        )
        require(
            Attendance.objects.filter(
                student=enrollment.student, lesson=lesson, status__in=["absent", "excused"]
            ).exists(),
            "К занятию можно привязать только подтверждённый пропуск",
        )
        require(
            not StudyTask.objects.filter(student=enrollment.student, lesson=lesson)
            .exclude(state__in=FINISHED)
            .exists(),
            "По этому пропуску уже есть активное задание",
        )
    task = StudyTask.objects.create(
        section=enrollment.section,
        student=enrollment.student,
        author=actor,
        lesson=lesson,
        title=text_value(data["title"], 120),
        body=text_value(data["body"], 2500),
        deadline=validate_deadline(data["deadline"]),
    )
    record_event(task, actor, "create", f"Срок выполнения до {task.deadline:%d.%m.%Y}")
    return {"id": task.id}


@transaction.atomic
def task_update(actor, data):
    require(actor.role in ("teacher", "student"))
    task = visible_tasks(actor).select_for_update().get(pk=data["id"])
    require(
        task.version == int(data["version"]),
        "Задание обновилось. Откройте его заново перед отправкой.",
    )
    require(task.state not in FINISHED, "Работа закрыта")
    action = data["action"]
    text = text_value(data["text"], 3000)
    if action == "extend":
        require(actor.role == "teacher")
        new = validate_deadline(data["deadline"])
        require(new > task.deadline, "Новая дата должна быть позже прежней")
        text = f"{task.deadline:%d.%m.%Y} → {new:%d.%m.%Y}. {text}"
        task.deadline = new
    elif action == "comment":
        pass
    else:
        require(action in TRANSITIONS, "Действие недоступно")
        role, states, target = TRANSITIONS[action]
        require(actor.role == role and task.state in states, "Смена статуса недоступна")
        if action == "submit" and timezone.localdate() > task.deadline:
            text = "После срока. " + text
        task.state = target
    task.version += 1
    task.save()
    record_event(task, actor, action, text)
    return {"id": task.id, "state": task.state, "version": task.version}


def streak(values):
    run = 0
    longest = 0
    for status in values:
        if status == "absent":
            run += 1
            longest = max(run, longest)
        else:
            run = 0
    return longest


def attendance_metrics(statuses, threshold):
    counts = Counter(statuses)
    marked = len(statuses) - counts[None]
    done = sum(counts[key] for key in PRESENT)
    rate = round(100 * done / marked, 1) if marked else None
    tail = [s for s in statuses if s is not None][-4:]
    recent = sum(s in PRESENT for s in tail)
    return {
        "present": done,
        "hours": done * 2,
        "rate": rate,
        "marked": marked,
        "missing": counts[None],
        "late": counts["late"],
        "absent": counts["absent"],
        "excused": counts["excused"],
        "longest": streak(statuses),
        "recent": recent,
        "recentCount": len(tail),
        "attention": bool(marked and done * 100 < threshold * marked),
    }


def scoped_section(actor, group):
    require(actor.role in ("teacher", "admin"))
    query = Section.objects.filter(term=Term.objects.order_by("start").first())
    if actor.role == "teacher":
        query = query.filter(teacher=actor)
    return query.select_related("course", "teacher").get(pk=group)


def lesson_series(section):
    return list(
        Lesson.objects.filter(
            section=section, day__lte=timezone.localdate(), cancelled=False
        ).order_by("day", "pair", "pk")
    )


def progress_dashboard(actor, data):
    group = scoped_section(actor, data["group"])
    threshold = int(data.get("threshold", 80))
    require(0 <= threshold <= 100, "Порог должен быть от 0 до 100")
    members = Enrollment.objects.filter(section=group).select_related("student__cohort")
    series = lesson_series(group)
    matrix = defaultdict(dict)
    for student, lesson, status in Attendance.objects.filter(lesson__in=series).values_list(
        "student_id", "lesson_id", "status"
    ):
        matrix[student][lesson] = status
    pending = Counter(
        StudyTask.objects.filter(section=group)
        .exclude(state__in=FINISHED)
        .values_list("student_id", flat=True)
    )
    students = []
    totals = defaultdict(Counter)
    for enrollment in members:
        person = enrollment.student
        values = [
            matrix[person.pk].get(lesson.id) if enrollment.covers(lesson) else "before"
            for lesson in series
        ]
        for lesson, value in zip(series, values):
            totals[lesson.pk][value] += 1
        students.append(
            {
                "id": person.pk,
                "number": person.number,
                "name": person.name,
                "cohort": person.cohort.code,
                "open": pending[person.pk],
                "history": values,
                **attendance_metrics([v for v in values if v != "before"], threshold),
            }
        )
    students.sort(key=lambda s: (s["rate"] is None, s["rate"], s["number"]))
    trend = []
    for lesson in series:
        row = totals[lesson.pk]
        done = sum(row[s] for s in PRESENT)
        marked = len(students) - row[None] - row["before"]
        trend.append(
            {
                "id": lesson.pk,
                "day": lesson.day,
                "time": TIMES[lesson.pair],
                "topic": lesson.topic,
                "present": done,
                "marked": marked,
                "rate": round(100 * done / marked, 1) if marked else None,
            }
        )
    marked = sum(s["marked"] for s in students)
    present = sum(s["present"] for s in students)
    return {
        "students": students,
        "trend": trend,
        "threshold": threshold,
        "below": sum(s["attention"] for s in students),
        "missing": sum(s["missing"] for s in students),
        "open": sum(s["open"] for s in students),
        "rate": round(100 * present / marked, 1) if marked else None,
    }


def progress_details(actor, data):
    section = scoped_section(actor, data["group"])
    member = Enrollment.objects.get(section=section, student_id=data["student"])
    tasks = list(
        StudyTask.objects.filter(section=section, student=member.student)
        .order_by("-created")
        .values("id", "title", "state", "deadline", "lesson_id")
    )
    active = {t["lesson_id"] for t in tasks if t["state"] not in FINISHED}
    missed = (
        Attendance.objects.filter(
            student=member.student,
            lesson__section=section,
            lesson__cancelled=False,
            lesson__day__lte=timezone.localdate(),
            status__in=["absent", "excused"],
        )
        .select_related("lesson")
        .order_by("-lesson__day")
    )
    scores = (
        Result.objects.filter(
            student=member.student, lesson__section=section, lesson__cancelled=False
        )
        .select_related("lesson", "standard")
        .order_by("standard_id", "lesson__day", "lesson__pair")
    )
    series = {}
    for result in scores:
        standard = result.standard
        item = series.setdefault(
            standard.pk,
            {
                "name": standard.name,
                "unit": standard.unit,
                "higher": standard.higher,
                "target": standard.target,
                "values": [],
            },
        )
        item["values"].append({"day": result.lesson.day, "value": result.value})
    return {
        "missed": [
            {
                "id": m.lesson_id,
                "day": m.lesson.day,
                "topic": m.lesson.topic,
                "status": m.status,
                "assigned": m.lesson_id in active,
            }
            for m in missed
        ],
        "tasks": tasks,
        "results": list(series.values()),
    }


def followup_request(actor, action, params):
    if action == "task-list":
        return task_index(actor)
    if action == "task-detail":
        return task_detail(actor, params["id"])
    if action == "task-issue":
        return issue_task(actor, params)
    if action == "task-update":
        return task_update(actor, params)
    if action == "monitor-overview":
        return progress_dashboard(actor, params)
    if action == "monitor-student":
        return progress_details(actor, params)
    raise ValueError("Раздел недоступен")
