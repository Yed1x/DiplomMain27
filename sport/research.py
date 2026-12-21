"""Исследование распределения без обращений к базе данных.

Входные данные содержат только сериализуемые значения. Один и тот же
снимок можно обработать в веб-приложении и из командной строки.
"""

from collections import Counter, defaultdict, deque
from math import ceil
from random import Random
from statistics import mean, median, pstdev

from .allocation import allocate, sequential

FORMAT = "tempo-study-1"


def check_inputs(data):
    if data["format"] != FORMAT:
        raise ValueError("Неизвестный формат эксперимента")
    if not 1 <= data["trials"] <= 500:
        raise ValueError("Число повторов должно быть от 1 до 500")
    if not 0 <= data["budget"] <= 200:
        raise ValueError("Можно добавить от 0 до 200 мест")
    if not data["requests"]:
        raise ValueError("Для эксперимента нужны поданные заявки")
    for group in data["groups"].values():
        if not 1 <= group["capacity"] <= group["ceiling"]:
            raise ValueError("Лимит вне вместимости зала")
    for student, choices in data["requests"].items():
        if student not in data["profiles"]:
            raise ValueError("Отсутствует профиль участника")
        ranks = [r for g, r in choices]
        sections = [g for g, r in choices]
        if sorted(set(ranks)) != ranks or not set(ranks) <= {1, 2, 3}:
            raise ValueError("Некорректный порядок приоритетов")
        if len(set(sections)) != len(sections):
            raise ValueError("Повторная группа в заявке")
        if set(sections) - set(data["groups"]):
            raise ValueError("Группа заявки отсутствует в снимке")


def roster_for(requests, limits, matches):
    """Проверка допустимости назначения и построение обратного индекса."""
    roster = {g: [] for g in limits}
    for student, (group, rank) in matches.items():
        if not any(group == g and rank == r for g, r in requests[student]):
            raise ValueError("Назначение отсутствует в списке приоритетов")
        roster[group].append(student)
        if len(roster[group]) > limits[group]:
            raise ValueError("При распределении превышена вместимость")
    return roster


def alternating_search(requests, limits, matches):
    """Обход от незачисленных. Для каждой достижимой группы запоминаем вход."""
    roster = roster_for(requests, limits, matches)
    students = {s for s in requests if s not in matches}
    queue = deque(sorted(students))
    parent = {}
    while queue:
        student = queue.popleft()
        for group, rank in requests[student]:
            if group in parent:
                continue
            parent[group] = student, rank
            if len(roster[group]) < limits[group]:
                raise ValueError("Найден путь к свободному месту. Охват не максимален.")
            for other in roster[group]:
                if other not in students:
                    students.add(other)
                    queue.append(other)
    return students, parent


def certificate(requests, limits, matches):
    """Число студентов вне достижимого множества плюс все доступные ему места."""
    students, parent = alternating_search(requests, limits, matches)
    capacity = sum(limits[g] for g in parent)
    outside = len(requests) - len(students)
    upper_bound = outside + capacity
    if len(matches) != upper_bound:
        raise ValueError("Не сошлась верхняя граница охвата")
    return {
        "reachable": len(students),
        "groups": len(parent),
        "seats": capacity,
        "outside": outside,
        "bound": upper_bound,
        "shortage": len(students) - capacity,
        "empty": sum(not choices for choices in requests.values()),
    }


def plan_expansion(requests, group_info, base_matches, budget):
    """Добавляем место только там, где оно действительно увеличит охват.

    На каждом шаге восстанавливаем путь к незачисленному и обновляем
    временное назначение. После выбора лимитов приоритеты решаются заново.
    """
    limits = {g: x["capacity"] for g, x in group_info.items()}
    matches = dict(base_matches)
    routes = []
    demand = Counter(g for options in requests.values() for g, _ in options)
    for _ in range(budget):
        _, parent = alternating_search(requests, limits, matches)
        available = [g for g in parent if limits[g] < group_info[g]["ceiling"]]
        if not available:
            break

        # Предпочитаем прямые назначения, более высокий приоритет и больший спрос.
        def priority(g):
            student, rank = parent[g]
            return (student in matches, rank, -demand[g], g)

        free = min(available, key=priority)
        limits[free] += 1
        path = []
        while free is not None:
            student, rank = parent[free]
            old = matches.get(student)
            path.append({"to": free, "from": old[0] if old else None, "rank": rank})
            matches[student] = (free, rank)
            free = old[0] if old else None
        routes.append(path)
    return limits, routes


def percentile(values, proportion):
    ordered = sorted(values)
    index = max(0, ceil(len(ordered) * proportion) - 1)
    return ordered[index]


def describe(values):
    return {
        "min": min(values),
        "p05": percentile(values, 0.05),
        "median": median(values),
        "mean": round(mean(values), 2),
        "p95": percentile(values, 0.95),
        "max": max(values),
        "sd": round(pstdev(values), 2),
    }


def sample_orders(requests, limits, trials, seed):
    """Каждый повтор использует отдельное воспроизводимое число жеребьёвки."""
    ordered = sorted(requests)
    samples = []
    for i in range(trials):
        draw = ordered.copy()
        Random(seed + i).shuffle(draw)
        matches = sequential(requests, limits, draw)
        ranks = Counter(rank for _, rank in matches.values())
        samples.append(
            {
                "seed": seed + i,
                "count": len(matches),
                "first": ranks[1],
                "second": ranks[2],
                "third": ranks[3],
                "lost": len(draw) - len(matches),
            }
        )
    return samples


def histogram(values, bins=12):
    left = min(values)
    right = max(values)
    width = max(1, ceil((right - left + 1) / bins))
    counts = Counter((value - left) // width for value in values)
    return [
        {"from": start, "to": min(right, start + width - 1), "count": counts[i]}
        for i, start in enumerate(range(left, right + 1, width))
    ]


def metrics(requests, limits, matches):
    ranks = Counter(rank for g, rank in matches.values())
    valid = sum(bool(options) for options in requests.values())
    return {
        "enrolled": len(matches),
        "valid": valid,
        "applicants": len(requests),
        "first": ranks[1],
        "second": ranks[2],
        "third": ranks[3],
        "unassigned": len(requests) - len(matches),
        "vacancies": sum(limits.values()) - len(matches),
        "certificate": certificate(requests, limits, matches),
    }


def participants_by(requests, profiles, before, after, dimension):
    buckets = defaultdict(Counter)
    for student in requests:
        label = profiles[student][dimension]
        row = buckets[label]
        row["total"] += 1
        row["valid"] += bool(requests[student])
        row["before"] += student in before
        row["after"] += student in after
        row["first"] += student in after and after[student][1] == 1
        row["gain"] += student not in before and student in after
        row["loss"] += student in before and student not in after
    return [{"label": label, **counts} for label, counts in sorted(buckets.items())]


def group_report(data, limits, before, after):
    requests = data["requests"]
    demand = Counter(g for opts in requests.values() for g, r in opts)
    first = Counter(g for opts in requests.values() for g, r in opts if r == 1)
    unmet = Counter(
        g for student, opts in requests.items() if student not in before for g, r in opts
    )
    old = Counter(g for g, r in before.values())
    new = Counter(g for g, r in after.values())
    rows = []
    for g, group in data["groups"].items():
        rows.append(
            {
                "code": group["code"],
                "course": group["course"],
                "room": group["room"],
                "limit": group["capacity"],
                "ceiling": group["ceiling"],
                "demand": demand[g],
                "first": first[g],
                "unmet": unmet[g],
                "before": old[g],
                "after": new[g],
                "added": limits[g] - group["capacity"],
                "free": limits[g] - new[g],
            }
        )
    return sorted(rows, key=lambda x: (-x["added"], -x["unmet"], -x["first"], x["code"]))


def movements(requests, before, after):
    transitions = [[0] * 4 for _ in range(4)]
    for student in requests:
        old = before.get(student, (None, 0))[1]
        new = after.get(student, (None, 0))[1]
        transitions[old][new] += 1
    return transitions


def run_study(data):
    check_inputs(data)
    requests = data["requests"]
    seed = data["seed"]
    limits = {k: v["capacity"] for k, v in data["groups"].items()}
    original = allocate(requests, limits, seed)
    summary = metrics(requests, limits, original)
    samples = sample_orders(requests, limits, data["trials"], seed)
    rates = [s["count"] for s in samples]
    if max(rates) > len(original):
        raise ValueError("Последовательный метод превысил границу охвата")
    expanded, routes = plan_expansion(requests, data["groups"], original, data["budget"])
    improved = allocate(requests, expanded, seed) if routes else original
    scenario = metrics(requests, expanded, improved)
    if len(improved) != len(original) + len(routes):
        raise ValueError("Охват не совпадает с числом добавленных мест")
    return {
        "format": FORMAT,
        "seed": seed,
        "trials": data["trials"],
        "budget": data["budget"],
        "spent": len(routes),
        "baseline": summary,
        "scenario": scenario,
        "sequential": describe(rates),
        "first": describe([s["first"] for s in samples]),
        "histogram": histogram(rates),
        "trialsData": samples,
        "excluded": data["excluded"],
        "groups": group_report(data, expanded, original, improved),
        "segments": {
            dimension: participants_by(requests, data["profiles"], original, improved, dimension)
            for dimension in ["faculty", "year", "access", "choices"]
        },
        "changes": movements(requests, original, improved),
        "paths": [
            [
                {
                    "from": data["groups"][step["from"]]["code"] if step["from"] else None,
                    "to": data["groups"][step["to"]]["code"],
                    "rank": step["rank"],
                }
                for step in path
            ]
            for path in routes
        ],
    }
