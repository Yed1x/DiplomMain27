from datetime import timedelta
from secrets import token_urlsafe

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils.timezone import localdate, now

from .registry import manage_code

from .models import (
    Audit,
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
        cls.admin = Person.objects.create(
            number="A01",
            name="Декан",
            role="admin",
            account=User.objects.create_user(username="admin"),
        )
        cls.student = Person.objects.create(
            number="0001-AB", name="Яна Фролова", role="student", cohort=cls.cohort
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
            "number": " 0001-ab ",
            "code": manage_code(self.admin, self.student.pk)["code"],
            "name": "Другое Имя",
            "cohort": -1,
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
        self.assertEqual(student.pk, self.student.pk)
        self.assertEqual(student.name, "Яна Фролова")
        self.assertEqual(student.number, "0001-AB")
        self.assertFalse(student.activation_hash)
        self.assertIsNone(student.activation_until)
        self.assertNotEqual(student.account.password, self.fields["password"])
        self.assertTrue(student.account.check_password(self.fields["password"]))
        self.assertEqual(self.post("state")["me"]["id"], student.pk)
        self.post("demo", 400, role="teacher")
        self.post("logout")
        self.post("signin", 400, username="student42", password="incorrect")
        self.post("signin", username="student42", password=self.fields["password"])
        self.assertEqual(self.post("state")["me"]["role"], "student")

    def test_duplicate_and_invalid(self):
        self.post("signup", 400, **{**self.fields, "code": ""})
        self.post("signup", 400, **{**self.fields, "repeat": "different"})
        self.post("signup", 400, **{**self.fields, "username": "admin"})
        self.assertFalse(Person.objects.filter(role="student", account__isnull=False).exists())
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
        self.student.adapted = True
        self.student.save(update_fields=["adapted"])
        self.post("signup", **self.fields, adapted=False)
        self.assertFalse(self.post("open-sections")["groups"])
        self.post("join-section", 400, id=self.group.pk)
        self.course.adaptive = True
        self.course.save()
        self.post("join-section", id=self.group.pk)

    @override_settings(DEMO_ENABLED=False)
    def test_disabled_demo(self):
        self.assertFalse(self.post("welcome")["demo"])
        self.post("demo", 400, role="teacher")

    def test_verify_requires_code_and_hides_directory(self):
        self.assertNotIn("cohorts", self.post("welcome"))
        self.post("demo", 400, role="admin")
        self.post("students", 401)
        self.post("issue-code", 401, id=self.student.pk)
        unknown = self.post("verify-ticket", 400, number="XXX", code=self.fields["code"])
        self.assertEqual(
            unknown, self.post("verify-ticket", 400, number=self.student.number, code="A" * 20)
        )
        self.assertNotIn(self.student.name, str(unknown))
        result = self.post(
            "verify-ticket", number="0001-ab", code=self.fields["code"].lower().replace("-", "")
        )
        self.assertEqual(
            result,
            dict(name=self.student.name, cohort=self.cohort.code, number=self.student.number),
        )
        self.post("state", 401)

    def test_revocation_between_verification_and_signup(self):
        self.post("verify-ticket", **self.fields)
        manage_code(self.admin, self.student.pk, revoke=True)
        self.post("signup", 400, **self.fields)
        self.assertFalse(User.objects.filter(username="student42").exists())

    def test_expired_code_and_reissue(self):
        Person.objects.filter(pk=self.student.pk).update(
            activation_until=now() - timedelta(seconds=1)
        )
        self.post("signup", 400, **self.fields)
        old = manage_code(self.admin, self.student.pk)
        new = manage_code(self.admin, self.student.pk)
        self.post("verify-ticket", 400, number=self.student.number, code=old["code"])
        self.post("signup", **{**self.fields, "code": new["code"]})
        self.post("logout")
        self.post("signup", 400, **{**self.fields, "username": "another", "code": new["code"]})
        self.assertFalse(User.objects.filter(username="another").exists())

    def test_only_admin_can_manage_codes(self):
        self.client.force_login(self.teacher.account)
        self.post("issue-code", 400, id=self.student.pk)
        self.post("revoke-code", 400, id=self.student.pk)
        self.client.force_login(self.admin.account)
        self.post("issue-code", 400, id=self.teacher.pk)
        result = self.post("issue-code", id=self.student.pk)
        self.student.refresh_from_db()
        directory = self.post("students")
        self.assertEqual(directory["items"][0]["activation"], "issued")
        self.assertNotIn(self.student.activation_hash, str(directory))
        self.assertNotIn(result["code"], str(list(Audit.objects.values())))
        self.post("revoke-code", id=self.student.pk)
        self.assertEqual(self.post("students")["items"][0]["activation"], "new")

    def test_imported_student_keeps_enrollment(self):
        self.client.force_login(self.admin.account)
        self.post("import", text="number;name;cohort;adapted\n123abc;Иван Петров;ПИ-301;0")
        person = Person.objects.get(number="123ABC")
        enrollment = Enrollment.objects.create(
            student=person, term=self.current, section=self.group
        )
        code = self.post("issue-code", id=person.pk)["code"]
        self.post("logout")
        self.post("signup", 400, **{**self.fields, "code": code})
        self.post("signup", **{**self.fields, "code": code, "number": person.number})
        self.assertEqual(self.post("open-sections")["current"], self.group.pk)
        self.assertEqual(Enrollment.objects.get().pk, enrollment.pk)
        self.post("issue-code", 400, id=self.student.pk)
        self.client.force_login(self.admin.account)
        self.post("issue-code", 400, id=person.pk)

    @override_settings(DEMO_ENABLED=True)
    def test_demo_requires_admin_password_and_expires_on_change(self):
        password = token_urlsafe(20)
        admin = self.admin.account
        admin.set_password(password)
        admin.save()
        self.post("demo", 400, role="teacher")
        self.post("signin", username="admin", password=password)
        self.post("demo", role="teacher")
        self.post("demo", role="admin")
        self.post("demo", role="teacher")
        admin.set_password(token_urlsafe(20))
        admin.save()
        self.post("demo", 400, role="admin")

    def test_activation_rate_limit_is_shared(self):
        for _ in range(15):
            self.post("verify-ticket", 400, number="unknown", code=self.fields["code"])
        self.assertIn("попыток", self.post("signup", 400, **self.fields)["error"])
