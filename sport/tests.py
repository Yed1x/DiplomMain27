from datetime import timedelta
from itertools import product
from random import Random

from django.test import SimpleTestCase, TestCase
from django.utils.timezone import localdate

from .allocation import allocate, example
from .models import (
    Application,
    Attendance,
    Audit,
    Block,
    Cohort,
    Course,
    Enrollment,
    Faculty,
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
    User,
)


class AlgorithmTests(SimpleTestCase):
    def test_paper(self):
        outcome = example()
        self.assertEqual((outcome["full"], outcome["missed"]), (80, 40))
        self.assertEqual(len(outcome["joint"]), 5)
        self.assertEqual(sum(r == 1 for g, r in outcome["joint"].values()), 4)

    def test_seed(self):
        req = {i: [("A", 1)] for i in range(50)}
        a = allocate(req, {"A": 7}, 42)
        self.assertEqual(a, allocate(dict(reversed(list(req.items()))), {"A": 7}, 42))
        self.assertEqual(len(a), 7)
        self.assertNotEqual(a, allocate(req, {"A": 7}, 43))

    def test_compare_to_exhaustive_search(self):
        rng = Random(90210)
        for sample in range(180):
            limits = {g: rng.randint(1, 2) for g in "ABC"}
            req = {
                i: list(zip(rng.sample(list(limits), rng.randint(0, 3)), [1, 2, 3]))
                for i in range(6)
            }

            def score(v):
                ranks = [r for g, r in v if g]
                return (len(ranks), ranks.count(1), ranks.count(2), ranks.count(3))

            best = max(
                score(v)
                for v in product(*[[(None, 0)] + a for a in req.values()])
                if all(sum(g == k for g, _ in v) <= limit for k, limit in limits.items())
            )
            actual = allocate(req, limits, sample)
            self.assertTrue(all(v in req[k] for k, v in actual.items()))
            self.assertTrue(
                all(sum(g == k for g, r in actual.values()) <= n for k, n in limits.items())
            )
            self.assertEqual(score(actual.values()), best)


class PortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = localdate()
        term = dict(deadline=today + timedelta(days=7), seed=77)
        cls.now = Term.objects.create(
            title="Первый", start=today - timedelta(weeks=5), published=True, **term
        )
        cls.future = Term.objects.create(title="Второй", start=today + timedelta(weeks=13), **term)
        faculty = Faculty.objects.create(title="ИТ")
        cls.cohort = Cohort.objects.create(faculty=faculty, code="ИТ-1", year=1)
        for role in ["student", "teacher", "admin"]:
            person = Person.objects.create(
                name=role,
                number=role,
                role=role,
                account=User.objects.create_user(username=role),
                cohort=cls.cohort if role == "student" else None,
            )
            setattr(cls, role, person)
        cls.room = Room.objects.create(name="Зал", capacity=10)
        cls.course = Course.objects.create(
            title="Йога", icon="flower-2", description="Занятия", level="Базовый"
        )

        def group(code, term, slot):
            return Section.objects.create(
                term=term,
                code=code,
                capacity=2,
                slots=[slot, slot + 15],
                room=cls.room,
                teacher=cls.teacher,
                course=cls.course,
            )

        cls.a = group("A", cls.future, 1)
        cls.b = group("B", cls.future, 2)
        cls.active = group("C", cls.now, 3)
        Enrollment.objects.create(student=cls.student, section=cls.active, term=cls.now)
        cls.lesson = Lesson.objects.create(
            section=cls.active, day=today, room=cls.room, pair=3, topic="Проверка"
        )

    def send(self, role, endpoint, status=200, **body):
        self.client.force_login(role.account)
        result = self.client.post("/api/" + endpoint, body, content_type="application/json")
        self.assertEqual(result.status_code, status, result.content[:150])
        return result.json()

    def test_roles(self):
        self.send(self.student, "database", 400)
        self.send(self.student, "preview", 400)
        self.send(self.teacher, "apply", 400, choices=[self.a.id])
        self.send(self.admin, "journal", 400, id=self.lesson.id)
        self.send(self.student, "students", 400)
        self.assertEqual(self.client.get("/export/report").status_code, 403)

    def test_import(self):
        template = "number;name;cohort;adapted\nS101;Иван Иванов;ИТ-1;0\n"
        self.send(self.admin, "import", 400, text=template + "S101;Пётр Петров;ИТ-1;1")
        self.assertFalse(Person.objects.filter(number="S101").exists())
        self.send(self.admin, "import", text=template)
        self.assertTrue(Person.objects.filter(number="S101").exists())
        self.assertEqual(len(self.send(self.admin, "database")["tables"]), 22)

    def test_reject_conflicts_and_rollback(self):
        self.send(self.student, "apply", choices=[self.a.id])
        Block.objects.create(term=self.future, cohort=self.cohort, slot=2)
        self.send(self.student, "apply", 400, choices=[self.b.id])
        self.send(self.student, "apply", 400, choices=[self.a.id] * 2)
        self.send(self.student, "apply", 400, choices=[self.active.id])
        self.assertEqual(Preference.objects.get().section, self.a)
        self.send(self.student, "apply", choices=[])
        self.assertFalse(Application.objects.exists())

    def test_adaptive_only(self):
        self.student.adapted = True
        self.student.save()
        self.send(self.student, "apply", 400, choices=[self.a.id])
        self.course.adaptive = True
        self.course.save()
        self.send(self.student, "apply", choices=[self.a.id])

    def test_outdated_run(self):
        self.send(self.student, "apply", choices=[self.a.id])
        self.send(self.admin, "preview")
        self.send(self.student, "apply", choices=[self.b.id])
        self.send(self.admin, "publish", 400, id=Run.objects.get().pk)
        self.assertFalse(Enrollment.objects.filter(term=self.future).exists())

    def test_publish_and_transfer(self):
        self.send(self.student, "apply", choices=[self.a.id, self.b.id])
        self.send(self.admin, "preview")
        run = Run.objects.get()
        self.assertGreaterEqual(run.stats["enrolled"], run.stats["baseline"])
        self.send(self.admin, "publish", id=run.pk)
        self.send(self.admin, "publish", 400, id=run.pk)
        self.send(self.student, "apply", 400, choices=[])
        self.send(
            self.admin, "transfer", number=self.student.number, group=self.b.id, reason="Перевод"
        )
        self.assertEqual(Enrollment.objects.get(term=self.future).section, self.b)
        self.assertTrue(Audit.objects.filter(detail__contains="A → B").exists())
        self.assertEqual(Message.objects.count(), 3)
        self.assertEqual(self.client.get("/export/allocation").status_code, 200)

    def test_journal(self):
        standard = Standard.objects.create(name="Бег", unit="с", target=30)
        body = dict(
            id=self.lesson.pk,
            marks={self.student.pk: "late"},
            scores={standard.pk: {self.student.pk: "25"}},
        )
        self.send(self.teacher, "save", **body)
        self.send(self.teacher, "save", **body)
        self.assertEqual(Attendance.objects.get().status, "late")
        self.assertEqual(Result.objects.get().value, 25)
        body["marks"] = {self.admin.pk: "absent"}
        self.send(self.teacher, "save", 400, **body)
        self.assertEqual(self.client.get("/export/results").status_code, 200)
        self.assertEqual(self.client.get("/export/attendance").status_code, 200)

    def test_absence_requires_correction(self):
        standard = Standard.objects.create(name="Бег", unit="с", target=30)
        Result.objects.create(student=self.student, lesson=self.lesson, standard=standard, value=22)
        body = dict(id=self.lesson.pk, marks={self.student.pk: "absent"}, scores={})
        self.send(self.teacher, "save", 400, **body)
        self.assertFalse(Attendance.objects.exists())
        body["scores"] = {standard.pk: {self.student.pk: ""}}
        self.send(self.teacher, "save", 400, **body)
        self.assertTrue(Result.objects.exists())
        self.send(self.teacher, "save", confirmClear=True, **body)
        self.assertFalse(Result.objects.exists())
        self.assertEqual(Attendance.objects.get().status, "absent")

    def test_cancel(self):
        self.send(self.student, "lesson", 400, id=self.lesson.pk, cancel=True)
        self.send(self.teacher, "lesson", id=self.lesson.pk, cancel=True)
        self.assertTrue(Lesson.objects.get().cancelled)
        self.assertEqual(self.student.inbox.count(), 1)
        self.send(
            self.teacher, "save", 400, id=self.lesson.pk, marks={self.student.pk: "late"}, scores={}
        )

    def test_room_conflict(self):
        d = localdate() + timedelta(days=2)
        if d.weekday() == 6:
            d += timedelta(days=1)
        Lesson.objects.create(section=self.active, day=d, pair=1, room=self.room, topic="Занято")
        self.send(self.admin, "lesson", 400, id=self.lesson.pk, day=str(d), pair=1, topic="Пример")
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.day, localdate())

    def test_planner_settings_are_private(self):
        from .planner import defaults

        config = defaults()
        config.update(preferred=[1], excluded=[2], favorites=[self.course.id])
        output = self.send(self.student, "planner-save", settings=config)
        self.assertEqual(output["suggested"], [self.a.pk])
        self.assertEqual(self.send(self.student, "planner-load")["settings"], config)
        self.assertFalse(Application.objects.exists())
        self.send(self.teacher, "planner-load", 400)
        config["excluded"] = [1]
        self.send(self.student, "planner-save", 400, settings=config)

    def test_study_isolated_and_reproducible(self):
        from .research import run_study
        from .models import Experiment

        self.send(self.student, "apply", choices=[self.a.id])
        self.send(self.student, "study-view", 400)
        data = self.send(self.admin, "study-create", name="Проверка", budget=5, trials=8, seed=12)
        experiment = Experiment.objects.get()
        self.assertEqual(data["report"], run_study(experiment.inputs))
        self.assertEqual(data["report"]["spent"], 0)
        self.assertEqual(self.client.get(f"/studies/{experiment.pk}/replay").status_code, 200)
        self.assertFalse(Run.objects.exists())
        self.assertFalse(Enrollment.objects.filter(term=self.future).exists())

    def test_resubmission_and_review(self):
        from .models import TaskEvent

        params = dict(
            title="Разбор",
            body="Опишите правила",
            student=self.student.id,
            group=self.active.id,
            deadline=str(localdate()),
        )
        self.send(self.student, "task-issue", 400, **params)
        key = self.send(self.teacher, "task-issue", **params)["id"]

        def update(actor, version, action, status=200):
            return self.send(
                actor,
                "task-update",
                status,
                id=key,
                version=version,
                action=action,
                text="Комментарий",
            )

        update(self.student, 1, "accept", 400)
        update(self.student, 1, "submit")
        update(self.teacher, 1, "accept", 400)
        update(self.teacher, 2, "revise")
        update(self.student, 3, "submit")
        self.assertEqual(update(self.teacher, 4, "accept")["state"], "done")
        update(self.student, 5, "comment", 400)
        self.assertEqual(TaskEvent.objects.filter(task_id=key).count(), 5)
        self.assertFalse(Attendance.objects.exists())

    def test_monitor_and_duplicate_tasks(self):
        Attendance.objects.create(lesson=self.lesson, student=self.student, status="absent")
        self.send(self.student, "monitor-overview", 400, group=self.active.pk)
        stats = self.send(self.teacher, "monitor-overview", group=self.active.pk)
        self.assertEqual(stats["below"], 1)
        self.assertEqual(stats["students"][0]["hours"], 0)
        params = dict(
            title="Тема",
            body="Задание",
            student=self.student.id,
            group=self.active.id,
            lesson=self.lesson.pk,
            deadline=str(localdate()),
        )
        self.send(self.teacher, "task-issue", **params)
        self.send(self.teacher, "task-issue", 400, **params)

    def test_personal_calendar(self):
        self.client.force_login(self.student.account)
        self.lesson.topic = "Длинная тема с запятой, точкой с запятой; и символами" * 2
        self.lesson.save()
        response = self.client.get("/schedule.ics")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.count(b"BEGIN:VEVENT"), 1)
        self.assertTrue(all(len(line) <= 75 for line in response.content.split(b"\r\n")))
        self.assertIn(b"\\,", response.content)
        self.client.force_login(self.admin.account)
        self.assertEqual(self.client.get("/schedule.ics").status_code, 403)


class ExperimentChecks(SimpleTestCase):
    def test_expansion_through_reassignment(self):
        from .research import plan_expansion, certificate

        requests = {"1": [("A", 1)], "2": [("A", 1), ("B", 2)], "3": [("B", 1)]}
        limits = {"A": 1, "B": 1}
        groups = {"A": {"capacity": 1, "ceiling": 1}, "B": {"capacity": 1, "ceiling": 2}}
        base = {"2": ("A", 1), "3": ("B", 1)}
        proof = certificate(requests, limits, base)
        self.assertEqual(proof["bound"], 2)
        expanded, routes = plan_expansion(requests, groups, base, 10)
        self.assertEqual(expanded, {"A": 1, "B": 2})
        self.assertEqual(len(routes[0]), 2)
        self.assertEqual(len(allocate(requests, expanded, 1)), 3)

    def test_bound_detects_unused_path(self):
        from .research import certificate

        with self.assertRaises(ValueError):
            certificate({"1": [("A", 1)]}, {"A": 1}, {})

    def test_empty_preferences(self):
        from .research import certificate

        output = certificate({"1": [], "2": [("A", 2)]}, {"A": 3}, {"2": ("A", 2)})
        self.assertEqual(output["empty"], 1)
        self.assertEqual(output["shortage"], 1)
