"""Снимки экспериментов, каталог запусков и экспорт обезличенных результатов."""

import csv
import io
import json
from collections import Counter

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone

from .models import Audit, Experiment, Person, Term
from .research import FORMAT, run_study
from .services import groups, require, snapshot


def freeze(term, trials, budget, seed):
    source = snapshot(term)
    require(source["requests"], "Нет заявок для исследования")
    participants = Person.objects.filter(application__term=term).select_related("cohort__faculty")
    lookup = {str(s.pk): s for s in participants}
    requests = {}
    profiles = {}
    for i, student_id in enumerate(sorted(source["requests"]), 1):
        person = lookup[student_id]
        alias = f"P{i:07}"
        choices = source["requests"][student_id]
        requests[alias] = choices
        profiles[alias] = {
            "year": f"{person.cohort.year} курс",
            "faculty": person.cohort.faculty.title,
            "access": "Адаптивный" if person.adapted else "Общий",
            "choices": str(len(choices)),
        }
    sections = {
        str(g.pk): {
            "code": g.code,
            "capacity": g.capacity,
            "ceiling": g.room.capacity,
            "course": g.course.title,
            "room": g.room.name,
        }
        for g in groups().filter(term=term, opened=True).order_by("pk")
    }
    return {
        "format": FORMAT,
        "requests": requests,
        "profiles": profiles,
        "groups": sections,
        "excluded": dict(Counter(row[3] for row in source["rejected"])),
        "trials": trials,
        "budget": budget,
        "seed": seed,
    }


def experiment_label(experiment):
    return {
        "id": experiment.pk,
        "name": experiment.name,
        "time": timezone.localtime(experiment.created).strftime("%d.%m.%Y %H:%M"),
    }


def create_experiment(actor, params):
    require(actor.role == "admin")
    name = params["name"].strip()
    require(1 <= len(name) <= 100, "Укажите название до 100 символов")
    trials = int(params["trials"])
    budget = int(params["budget"])
    seed = int(params["seed"])
    require(1 <= trials <= 500, "Допускается от 1 до 500 повторов")
    require(0 <= budget <= 200, "Допускается до 200 новых мест")
    require(0 <= seed <= 1000000000, "Число жеребьёвки вне диапазона")
    with transaction.atomic():
        term = Term.objects.select_for_update().order_by("start").last()
        data = freeze(term, trials, budget, seed)
    # Вычисление на зафиксированных данных не удерживает блокировку БД.
    report = run_study(data)
    with transaction.atomic():
        item = Experiment.objects.create(
            term=term, owner=actor, name=name, inputs=data, report=report
        )
        Audit.objects.create(
            actor=actor,
            action="Проведён эксперимент",
            detail=f"№ {item.pk} · {name} · {trials} повторов · резерв {budget}",
        )
    return item


def lab_request(actor, action, params):
    require(actor.role == "admin")
    if action == "study-create":
        item = create_experiment(actor, params)
    elif action == "study-view":
        query = Experiment.objects.defer("inputs").order_by("-pk")
        item = query.get(pk=int(params["id"])) if params.get("id") else query.first()
    else:
        raise ValueError("Исследование не найдено")
    history = Experiment.objects.only("id", "name", "created").order_by("-pk")
    return {
        "history": [experiment_label(record) for record in history],
        "current": experiment_label(item) if item else None,
        "report": item.report if item else None,
    }


def csv_response(filename, columns, rows):
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(
            [
                "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in row
            ]
        )
    response = HttpResponse("\ufeff" + output.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
    return response


def study_download(request, pk, kind):
    if not request.user.is_authenticated or request.user.person.role != "admin":
        return HttpResponse(status=403)
    item = Experiment.objects.filter(pk=pk).first()
    if not item:
        return HttpResponse(status=404)
    name = f"study-{pk}-{kind}"
    if kind == "trials":
        fields = ["seed", "count", "first", "second", "third", "lost"]
        return csv_response(
            name,
            ["Жеребьёвка", "Зачислено", "Первый", "Второй", "Третий", "Без места"],
            ([t[k] for k in fields] for t in item.report["trialsData"]),
        )
    if kind == "groups":
        fields = [
            "course",
            "code",
            "room",
            "limit",
            "ceiling",
            "demand",
            "first",
            "unmet",
            "before",
            "added",
            "after",
            "free",
        ]
        return csv_response(
            name,
            [
                "Курс",
                "Группа",
                "Площадка",
                "Лимит",
                "Предел",
                "Спрос",
                "Первый выбор",
                "Спрос незачисленных",
                "Было",
                "Добавлено",
                "Стало",
                "Резерв",
            ],
            ([g[k] for k in fields] for g in item.report["groups"]),
        )
    if kind == "replay":
        document = {"inputs": item.inputs, "report": item.report}
        body = json.dumps(document, ensure_ascii=False, indent=2)
        response = HttpResponse(body, content_type="application/json")
        response["Content-Disposition"] = f'attachment; filename="{name}.json"'
        return response
    return HttpResponse(status=404)
