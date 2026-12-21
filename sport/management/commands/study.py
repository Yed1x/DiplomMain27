import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from sport.experiments import create_experiment
from sport.models import Person, Term
from sport.research import run_study


class Command(BaseCommand):
    help = "Запуск численного эксперимента или проверка сохранённого протокола"

    def add_arguments(self, parser):
        parser.add_argument("--replay", type=Path)
        parser.add_argument("--budget", type=int, default=30)
        parser.add_argument("--trials", type=int, default=100)
        parser.add_argument("--seed", type=int)
        parser.add_argument("--name", default="Сравнение способов записи")

    def handle(self, *args, **params):
        if params["replay"]:
            try:
                payload = json.loads(params["replay"].read_text(encoding="utf-8-sig"))
                report = run_study(payload["inputs"])
            except (OSError, ValueError, TypeError, KeyError) as err:
                raise CommandError("Некорректный файл эксперимента") from err
            if payload.get("report") != report:
                raise CommandError("Результат отличается от сохранённого протокола")
            self.stdout.write("Протокол воспроизведён. Все значения совпадают.")
        else:
            if params["seed"] is None:
                params["seed"] = Term.objects.order_by("start").last().seed
            actor = Person.objects.get(account__username="admin")
            study = create_experiment(actor, params)
            report = study.report
            self.stdout.write(f"Эксперимент № {study.pk}")
        self.stdout.write(
            json.dumps(
                {key: report[key] for key in ["baseline", "scenario", "sequential"]},
                ensure_ascii=False,
                indent=2,
            )
        )
