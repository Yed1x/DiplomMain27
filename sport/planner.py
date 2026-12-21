"""Персональный подбор спортивных групп с объяснением оценки."""

from collections import Counter

from django.db import transaction
from django.db.models import Count, Q

from .models import Course, PlannerProfile, Term
from .services import allowed, blocked, group_data, groups, require


def defaults():
    return {
        "favorites": [],
        "preferred": [],
        "excluded": [],
        "level": "",
        "weights": {"sport": 45, "time": 35, "level": 10, "demand": 10},
        "diverse": True,
    }


def ids(values, valid, maximum):
    require(isinstance(values, list) and len(values) <= maximum, "Слишком много вариантов")
    clean = [int(v) for v in values]
    require(len(clean) == len(set(clean)), "Есть повторные предпочтения")
    require(set(clean) <= valid, "Недопустимый вариант")
    return clean


def validate_preferences(source, courses, fixed):
    slots = set(range(30)) - fixed
    preferred = ids(source["preferred"], slots, 30)
    excluded = ids(source["excluded"], slots, 30)
    require(not set(preferred).intersection(excluded), "Противоречивые пожелания по времени")
    favorites = ids(source["favorites"], set(courses), 5)
    level = source["level"]
    require(not level or level in {c.level for c in courses.values()}, "Уровень не найден")
    weights = {}
    for criterion in defaults()["weights"]:
        value = int(source["weights"][criterion])
        require(0 <= value <= 100, "Важность критерия должна быть от 0 до 100")
        weights[criterion] = value
    require(sum(weights.values()) > 0, "Выберите хотя бы один значимый критерий")
    return {
        "preferred": preferred,
        "excluded": excluded,
        "favorites": favorites,
        "level": level,
        "weights": weights,
        "diverse": bool(source["diverse"]),
    }


def evaluate(group, preferences):
    favorites = preferences["favorites"]
    preferred = set(preferences["preferred"])
    desired = preferences["level"]
    selected = set(group.slots) & preferred
    sport = 1.0
    if favorites:
        sport = 1 - favorites.index(group.course_id) / 5 if group.course_id in favorites else 0
    interest = group.demand / group.capacity
    values = {
        "sport": sport,
        "time": len(selected) / len(group.slots) if preferred else 1.0,
        "level": int(not desired or group.course.level == desired),
        "demand": 1 / (1 + interest),
    }
    weights = preferences["weights"]
    used = {
        "sport": bool(favorites),
        "time": bool(preferred),
        "level": bool(desired),
        "demand": True,
    }
    total = sum(weight for k, weight in weights.items() if used[k])
    parts = {}
    for k, value in values.items():
        maximum = 100 * weights[k] / total if used[k] and total else 0
        parts[k] = {
            "used": used[k] and bool(weights[k]),
            "maximum": round(maximum, 2),
            "points": round(maximum * value, 2),
        }
    points = sum(weights[k] * value for k, value in values.items() if used[k])
    score = round(100 * points / total, 2) if total else None
    return {
        "score": score,
        "parts": parts,
        "timeMatches": len(selected),
        "interest": round(interest, 2),
        "favorite": favorites.index(group.course_id) + 1 if group.course_id in favorites else None,
    }


def shortlist(rows, diverse):
    """Формируем только подсказку. Сама заявка здесь не изменяется."""
    result = []
    chosen = set()
    if diverse:
        for row in rows:
            if row["course"] not in chosen:
                chosen.add(row["course"])
                result.append(row["id"])
            if len(result) == 3:
                return result
    for row in rows:
        if len(result) == 3:
            break
        if row["id"] not in result:
            result.append(row["id"])
    return result


def group_statistics(rows):
    by_course = {}
    for row in rows:
        summary = by_course.setdefault(
            row["course"],
            {
                "id": row["course"],
                "title": row["title"],
                "count": 0,
                "best": row["score"],
                "demand": 0,
                "places": 0,
            },
        )
        summary["count"] += 1
        summary["demand"] += row["demand"]
        summary["places"] += row["capacity"]
    return list(by_course.values())


def recommendation(actor, term, preferences, fixed):
    available = (
        groups()
        .filter(term=term)
        .annotate(demand=Count("preference", filter=Q(preference__rank=1)))
        .order_by("code")
    )
    reasons = Counter()
    rows = []
    for group in available:
        failure = blocked(group, actor.adapted, fixed)
        if failure:
            reasons[failure] += 1
            continue
        if set(group.slots).intersection(preferences["excluded"]):
            reasons["Личная занятость"] += 1
            continue
        rows.append(
            {
                **group_data(group),
                **evaluate(group, preferences),
                "level": group.course.level,
                "demand": group.demand,
            }
        )
    rows.sort(key=lambda row: (-(row["score"] or 0), row["code"]))
    return {
        "fixed": sorted(fixed),
        "settings": preferences,
        "groups": rows,
        "excluded": dict(reasons),
        "suggested": shortlist(rows, preferences["diverse"]),
        "courses": group_statistics(rows),
    }


@transaction.atomic
def planner_request(actor, action, params):
    require(actor.role == "student")
    term = Term.objects.select_for_update().order_by("start").last()
    courses = Course.objects.in_bulk()
    fixed = allowed(actor, term)
    stored = PlannerProfile.objects.filter(student=actor, term=term).first()
    if action == "planner-load":
        preferences = stored.preferences if stored else defaults()
        # Учебный отдел мог изменить сетку или список доступных уровней.
        for key in ["preferred", "excluded"]:
            preferences[key] = [s for s in preferences[key] if s not in fixed]
        preferences["favorites"] = [k for k in preferences["favorites"] if k in courses]
        if preferences["level"] not in {c.level for c in courses.values()}:
            preferences["level"] = ""
    elif action == "planner-save":
        preferences = validate_preferences(params["settings"], courses, fixed)
        PlannerProfile.objects.update_or_create(
            student=actor, term=term, defaults={"preferences": preferences}
        )
    else:
        raise ValueError("Раздел подбора не найден")
    return recommendation(actor, term, preferences, fixed)
