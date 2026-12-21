"""Перенос индивидуального расписания в календари с поддержкой iCalendar."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from django.http import HttpResponse
from .models import Lesson
from .services import TIMES, personal_lessons


def escaped(value):
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def fold(line):
    """Перенос по октетам UTF-8 без разрыва символа."""
    parts = []
    size = 0
    current = []
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            parts.append("".join(current))
            current = [" "]
            size = 1
        current.append(char)
        size += width
    parts.append("".join(current))
    return "\r\n".join(parts)


def utc_date(value):
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def event(lesson, stamp):
    hour, minute = map(int, TIMES[lesson.pair].split(":"))
    start = datetime.combine(lesson.day, datetime.min.time(), tzinfo=ZoneInfo("Europe/Moscow"))
    start = start.replace(hour=hour, minute=minute)
    end = start + timedelta(minutes=90)
    title = f"{lesson.section.course.title} · {lesson.section.code}"
    details = f"{lesson.topic}\nПреподаватель · {lesson.section.teacher.name}"
    return [
        "BEGIN:VEVENT",
        f"UID:tempo-lesson-{lesson.pk}@tempo.local",
        f"DTSTAMP:{utc_date(stamp)}",
        f"DTSTART:{utc_date(start)}",
        f"DTEND:{utc_date(end)}",
        "SUMMARY:" + escaped(title),
        "DESCRIPTION:" + escaped(details),
        "LOCATION:" + escaped(lesson.room.name),
        "STATUS:" + ("CANCELLED" if lesson.cancelled else "CONFIRMED"),
        "END:VEVENT",
    ]


def export_calendar(request):
    if not request.user.is_authenticated:
        return HttpResponse(status=403)
    actor = request.user.person
    query = Lesson.objects.select_related("section__course", "section__teacher", "room")
    if actor.role == "student":
        query = query.filter(pk__in=personal_lessons(actor))
    elif actor.role == "teacher":
        query = query.filter(section__teacher=actor, section__term__published=True)
    else:
        return HttpResponse(status=403)
    stamp = datetime.now(timezone.utc)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Tempo//Physical Education//RU",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Темп · Физкультура",
    ]
    for lesson in query.order_by("day", "pair", "pk"):
        lines.extend(event(lesson, stamp))
    lines.append("END:VCALENDAR")
    output = "\r\n".join(fold(line) for line in lines) + "\r\n"
    response = HttpResponse(output, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="tempo.ics"'
    response["Cache-Control"] = "private, no-store"
    return response
