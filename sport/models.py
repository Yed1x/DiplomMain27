from django.contrib.auth.models import User
from django.db import models as m

FK = m.ForeignKey
KEEP = m.PROTECT


class Faculty(m.Model):
    title = m.CharField(max_length=100, unique=True)


class Cohort(m.Model):
    code = m.CharField(max_length=20, unique=True)
    faculty = FK(Faculty, KEEP)
    year = m.PositiveSmallIntegerField()


class Person(m.Model):
    account = m.OneToOneField(User, m.CASCADE, null=True)
    role = m.CharField(
        max_length=12,
        choices=[("student", "Студент"), ("teacher", "Преподаватель"), ("admin", "Администратор")],
    )
    name = m.CharField(max_length=120, db_index=True)
    number = m.CharField(max_length=20, unique=True)
    cohort = FK(Cohort, KEEP, null=True)
    adapted = m.BooleanField(default=False)


class Term(m.Model):
    title = m.CharField(max_length=60, unique=True)
    start = m.DateField()
    deadline = m.DateField()
    seed = m.PositiveIntegerField()
    published = m.BooleanField(default=False)


class Course(m.Model):
    title = m.CharField(max_length=80, unique=True)
    description = m.TextField()
    icon = m.CharField(max_length=32)
    adaptive = m.BooleanField(default=False)
    level = m.CharField(max_length=32)


class Room(m.Model):
    name = m.CharField(max_length=100, unique=True)
    capacity = m.PositiveSmallIntegerField()


class Section(m.Model):
    term = FK(Term, KEEP)
    course = FK(Course, KEEP)
    teacher = FK(Person, KEEP)
    room = FK(Room, KEEP)
    code = m.CharField(max_length=24)
    capacity = m.PositiveSmallIntegerField()
    # Номера слотов в недельной сетке. Пять пар в день, понедельник — суббота.
    slots = m.JSONField()
    opened = m.BooleanField(default=True)

    class Meta:
        unique_together = ("term", "code")
        constraints = [m.CheckConstraint(condition=m.Q(capacity__gte=1), name="positive_limit")]


class Block(m.Model):
    term = FK(Term, KEEP)
    cohort = FK(Cohort, KEEP)
    slot = m.PositiveSmallIntegerField()

    class Meta:
        unique_together = ("term", "cohort", "slot")


class Application(m.Model):
    student = FK(Person, KEEP)
    term = FK(Term, KEEP)
    submitted = m.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("student", "term")


class Preference(m.Model):
    application = FK(Application, m.CASCADE, related_name="choices")
    section = FK(Section, KEEP)
    rank = m.PositiveSmallIntegerField()

    class Meta:
        unique_together = [("application", "section"), ("application", "rank")]
        constraints = [m.CheckConstraint(condition=m.Q(rank__range=(1, 3)), name="valid_rank")]


class Enrollment(m.Model):
    student = FK(Person, KEEP)
    section = FK(Section, KEEP, related_name="members")
    term = FK(Term, KEEP)

    class Meta:
        unique_together = ("student", "term")


class Lesson(m.Model):
    section = FK(Section, KEEP, related_name="lessons")
    day = m.DateField(db_index=True)
    pair = m.PositiveSmallIntegerField()
    room = FK(Room, KEEP)
    topic = m.CharField(max_length=120)
    cancelled = m.BooleanField(default=False)

    class Meta:
        indexes = [m.Index(fields=["section", "day"])]
        constraints = [
            m.UniqueConstraint(
                fields=["day", "pair", "room"],
                condition=m.Q(cancelled=False),
                name="unique_room_booking",
            )
        ]


class Attendance(m.Model):
    lesson = FK(Lesson, KEEP, related_name="marks")
    student = FK(Person, KEEP, related_name="marks")
    status = m.CharField(max_length=8)

    class Meta:
        unique_together = ("lesson", "student")
        constraints = [
            m.CheckConstraint(
                condition=m.Q(status__in=["present", "late", "absent", "excused"]),
                name="valid_mark",
            )
        ]


class Standard(m.Model):
    name = m.CharField(max_length=80)
    unit = m.CharField(max_length=16)
    target = m.FloatField()
    higher = m.BooleanField(default=True)


class Result(m.Model):
    lesson = FK(Lesson, KEEP)
    student = FK(Person, KEEP)
    standard = FK(Standard, KEEP)
    value = m.FloatField()

    class Meta:
        unique_together = ("student", "lesson", "standard")


class Message(m.Model):
    recipient = FK(Person, m.CASCADE, related_name="inbox")
    sender = FK(Person, KEEP, null=True, related_name="sent")
    title = m.CharField(max_length=100)
    body = m.TextField()
    created = m.DateTimeField(auto_now_add=True)
    read = m.BooleanField(default=False)


class Audit(m.Model):
    actor = FK(Person, KEEP)
    action = m.CharField(max_length=100)
    detail = m.TextField()
    created = m.DateTimeField(auto_now_add=True)


class Run(m.Model):
    term = FK(Term, KEEP)
    created = m.DateTimeField(auto_now_add=True)
    snapshot = m.JSONField()
    matches = m.JSONField()
    stats = m.JSONField()
    published = m.BooleanField(default=False)
