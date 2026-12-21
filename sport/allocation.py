"""Распределение мест по трём приоритетам без внешнего решателя."""

from collections import deque
from itertools import permutations
from random import Random


def allocate(requests, limits, seed):
    """requests: {student: [(section, rank), ...]}. Лексикографический максимум.

    После добавления одного студента ищем лучший чередующийся путь.
    Конец пути — свободное место или студент, остающийся без места.
    Из оптимальности предыдущего решения следует отсутствие циклов
    с положительным выигрышем. Строгие улучшения сохраняют порядок ничьих.
    """
    base = len(requests) + 1
    score = {r: base**3 + base ** (3 - r) for r in (1, 2, 3)}
    order = sorted(requests)
    Random(seed).shuffle(order)
    roster = {g: {} for g in limits}
    matches = {}
    for start in order:
        gain, incoming, group_gain, via = {start: 0}, {}, {}, {}
        queue = deque([start])
        best, end, vacancy = 0, start, None
        while queue:
            s = queue.popleft()
            if gain[s] > best:
                best, end, vacancy = gain[s], s, None
            for g, rank in requests[s]:
                value = gain[s] + score[rank]
                if g in group_gain and group_gain[g] >= value:
                    continue
                group_gain[g], via[g] = value, (s, rank)
                if len(roster[g]) < limits[g]:
                    if value > best:
                        best, end, vacancy = value, None, g
                    continue
                for other, old_rank in roster[g].items():
                    delta = value - score[old_rank]
                    if other not in gain or gain[other] < delta:
                        gain[other], incoming[other] = delta, g
                        queue.append(other)
        if end == start:
            continue
        if end is not None:
            vacancy = incoming[end]
            del roster[vacancy][end], matches[end]
        while vacancy is not None:
            person, rank = via[vacancy]
            if person in matches:
                del roster[matches[person][0]][person]
            matches[person] = (vacancy, rank)
            roster[vacancy][person] = rank
            vacancy = incoming.get(person)
    return matches


def sequential(requests, limits, order):
    free = limits.copy()
    result = {}
    for student in order:
        for g, rank in requests[student]:
            if free[g]:
                free[g] -= 1
                result[student] = (g, rank)
                break
    return result


def example():
    req = {
        1: [("А", 1), ("Б", 2)],
        2: [("А", 1), ("Б", 2)],
        3: [("А", 1)],
        4: [("Б", 1)],
        5: [("В", 1)],
    }
    limits = {"А": 2, "Б": 2, "В": 1}
    full = missed = 0
    for order in permutations(req):
        if len(sequential(req, limits, order)) < len(req):
            missed += 1
        else:
            full += 1
    return dict(full=full, missed=missed, joint=allocate(req, limits, 42), requests=req)
