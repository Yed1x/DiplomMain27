from datetime import timedelta
from secrets import token_urlsafe

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils.timezone import localdate

from .models import (
    Block,
    Cohort,
    Course,
    Enrollment,
    Faculty,
    Lesson,
    Message,
    Person,
    Room,
    Section,
    Term,
)


class StudentRegistrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = localdate()
        cls.current = Term.objects.create(
            title="Сейчас",
            start=today - timedelta(weeks=4),
            deadline=today - timedelta(weeks=5),
            published=True,
            seed=8,
        )
        cls.future = Term.objects.create(
            title="Далее",
            start=today + timedelta(weeks=5),
            deadline=today + timedelta(weeks=4),
            seed=9,
        )
        cls.cohort = Cohort.objects.create(
            code="ПИ-301", year=3, faculty=Faculty.objects.create(title="ИТ")
        )
        cls.teacher = Person.objects.create(
            number="T91",
            role="teacher",
            name="Алексей Петров",
            account=User.objects.create_user(username="teacher"),
        )
        cls.course = Course.objects.create(title="Волейбол", icon="volleyball", level="Базовый")
        cls.room = Room.objects.create(name="Зал 1", capacity=10)
        cls.group = Section.objects.create(
            term=cls.current,
            code="В-01",
            slots=[1, 16],
            course=cls.course,
            teacher=cls.teacher,
            room=cls.room,
            capacity=1,
        )
        cls.past = Lesson.objects.create(
            day=today - timedelta(days=5), section=cls.group, room=cls.room, pair=1, topic="Архив"
        )
        cls.next = Lesson.objects.create(
            day=today + timedelta(days=2), section=cls.group, room=cls.room, pair=2, topic="Подача"
        )

    def setUp(self):
        cache.clear()
        password = token_urlsafe(20)
        self.fields = {
            "username": "Student42",
            "password": password,
            "repeat": password,
            "cohort": self.cohort.pk,
            "name": "Яна Фролова",
            "role": "admin",
        }

    def post(self, operation, status=200, **body):
        response = self.client.post("/api/" + operation, body, content_type="application/json")
        self.assertEqual(response.status_code, status, response.content[:160])
        return response.json()

    def test_creation_and_signin(self):
        self.assertFalse(self.post("welcome")["signedIn"])
        self.post("state", 401)
        self.post("signup", **self.fields)
        student = Person.objects.get(role="student")
        self.assertEqual(student.cohort, self.cohort)
        self.assertTrue(student.number.startswith("REG-"))
        self.assertNotEqual(student.account.password, self.fields["password"])
        self.assertTrue(student.account.check_password(self.fields["password"]))
        self.assertEqual(self.post("state")["me"]["id"], student.pk)
        self.post("demo", 400, role="teacher")
        self.post("logout")
        self.post("signin", 400, username="student42", password="incorrect")
        self.post("signin", username="student42", password=self.fields["password"])
        self.assertEqual(self.post("state")["me"]["role"], "student")

    def test_duplicate_and_invalid(self):
        self.post("signup", 400, **{**self.fields, "cohort": -1})
        self.post("signup", 400, **{**self.fields, "repeat": "different"})
        self.post("signup", 400, **{**self.fields, "username": "admin"})
        self.assertFalse(Person.objects.filter(role="student").exists())
        self.post("signup", **self.fields)
        self.post("logout")
        self.post("signup", 400, **{**self.fields, "username": "student42"})
        self.assertEqual(Person.objects.filter(role="student").count(), 1)

    def test_current_join_and_history(self):
        self.post("signup", **self.fields)
        self.assertEqual(self.post("open-sections")["groups"][0]["free"], 1)
        self.post("join-section", id=self.group.pk)
        self.post("join-section", id=self.group.pk)
        self.assertEqual(Enrollment.objects.count(), 1)
        self.assertEqual(Message.objects.filter(recipient=self.teacher).count(), 1)
        state = self.post("state")
        self.assertEqual([x["id"] for x in state["lessons"]], [self.next.pk])
        self.assertEqual(state["marks"], {})
        ics = self.client.get("/schedule.ics").content.decode()
        self.assertNotIn("Архив", ics)
        self.assertIn("Подача", ics)
        self.client.force_login(self.teacher.account)
        self.assertFalse(self.post("journal", id=self.past.pk)["roster"])
        self.assertEqual(len(self.post("journal", id=self.next.pk)["roster"]), 1)
        self.assertEqual(self.post("monitor-overview", group=self.group.pk)["missing"], 0)

    def test_recheck_last_place(self):
        self.post("signup", **self.fields)
        self.assertEqual(len(self.post("open-sections")["groups"]), 1)
        other = Person.objects.create(
            role="student", number="B3", name="Артём Иванов", cohort=self.cohort
        )
        Enrollment.objects.create(student=other, section=self.group, term=self.current)
        self.post("join-section", 400, id=self.group.pk)
        self.assertEqual(Enrollment.objects.count(), 1)
        self.assertFalse(self.post("open-sections")["groups"])

    def test_actual_lesson_conflict_and_cancellation(self):
        self.post("signup", **self.fields)
        block = Block.objects.create(
            term=self.current, cohort=self.cohort, slot=self.next.day.weekday() * 5 + self.next.pair
        )
        self.assertFalse(self.post("open-sections")["groups"])
        self.post("join-section", 400, id=self.group.pk)
        block.delete()
        self.next.cancelled = True
        self.next.save()
        self.post("join-section", 400, id=self.group.pk)
        self.assertFalse(Enrollment.objects.exists())

    def test_adaptive_filter(self):
        self.post("signup", **self.fields, adapted=True)
        self.assertFalse(self.post("open-sections")["groups"])
        self.post("join-section", 400, id=self.group.pk)
        self.course.adaptive = True
        self.course.save()
        self.post("join-section", id=self.group.pk)

    @override_settings(DEMO_ENABLED=False)
    def test_disabled_demo(self):
        self.assertFalse(self.post("welcome")["demo"])
        self.post("demo", 400, role="teacher")
