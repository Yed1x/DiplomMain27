from datetime import timedelta
from random import Random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.timezone import localdate

from sport.models import (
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
    Section,
    Standard,
    Term,
    User,
)

COURSES = [
    (
        "Лёгкая атлетика",
        "Беговая техника, интервальные тренировки, прыжки в длину и эстафеты.",
        "footprints",
        "Манеж",
        "ЛА",
    ),
    (
        "Волейбол",
        "Подача, приём мяча, командная тактика и учебные матчи.",
        "volleyball",
        "Игровой зал",
        "ВЛ",
    ),
    (
        "Плавание",
        "Техника кроля и брасса, работа над дыханием и выносливостью.",
        "waves",
        "Бассейн",
        "ПЛ",
    ),
    (
        "Баскетбол",
        "Ведение мяча, броски в движении, защита и игра 3 × 3.",
        "dribbble",
        "Баскетбольный зал",
        "БК",
    ),
    (
        "Фитнес",
        "Силовые круговые занятия, координация и мобильность.",
        "dumbbell",
        "Фитнес-зал",
        "ФТ",
    ),
    (
        "Настольный теннис",
        "Подачи, вращения, техника удара и парные турниры.",
        "circle-dot",
        "Зал тенниса",
        "ТН",
    ),
    (
        "Футбол",
        "Владение мячом, точные передачи и командные комбинации.",
        "goal",
        "Футбольное поле",
        "ФБ",
    ),
    (
        "Йога",
        "Баланс, гибкость и дыхательные упражнения в спокойном темпе.",
        "flower-2",
        "Студия йоги",
        "ЙГ",
    ),
    ("Бадминтон", "Перемещения по корту, короткая подача и атака.", "feather", "Корт", "БД"),
    (
        "Силовая подготовка",
        "Базовые упражнения с отягощениями и собственным весом.",
        "weight",
        "Тренажёрный зал",
        "СП",
    ),
    (
        "Адаптивная физкультура",
        "Адаптированный комплекс с индивидуальным темпом и паузами.",
        "heart-pulse",
        "Зал АФК",
        "АФ",
    ),
    (
        "Оздоровительная ходьба",
        "Адаптированная программа ходьбы с контролем темпа.",
        "mountain",
        "Крытая дорожка",
        "ОХ",
    ),
]
FIRST = [
    "Иван Антон Глеб Денис Матвей Роман Артём Павел Егор Алексей Андрей Руслан Борис Юрий Никита Максим Михаил Олег Тимур Лев Пётр Илья Кирилл Даниил Виктор".split(),
    "Мария Анна Светлана Полина Ольга Олеся Марина Дарья Кира Елена София Ксения Арина Вера Кристина Ева Диана Лидия Алина Алиса Виктория Варвара Милана Елизавета Яна".split(),
]
LAST = "Иванов Петров Сидоров Ковалёв Смирнов Волков Новиков Титов Никифоров Зимин Данилов Захаров Миронов Леонов Фролов Быков Серов Орлов Соколов Соловьёв Гусев Михайлов Тимофеев Антонов Калинин Егоров Лебедев Матвеев Павлов Макаров Беляев Зайцев Власов Королёв Попов Борисов Никитин Кузнецов Громов Савельев Комаров Степанов Белов Панов Осипов Тихонов Жуков Фёдоров Макеев Романов".split()
TOPICS = [
    "Техника безопасности и разминка",
    "Базовая техника",
    "Развитие координации",
    "Практическое занятие",
    "Работа в парах",
    "Контрольное занятие",
]


def schedule(group):
    for week in range(16):
        for i, slot in enumerate(group.slots):
            yield Lesson(
                section=group,
                room=group.room,
                pair=slot % 5,
                day=group.term.start + timedelta(days=week * 7 + slot // 5),
                topic=TOPICS[(week * 2 + i) % 6],
            )


class Command(BaseCommand):
    help = "Создание учебной базы. Повторный запуск сохраняет данные."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        if Term.objects.exists():
            return
        rng = Random(2026)
        today = localdate()
        monday = today - timedelta(days=today.weekday())
        autumn = 8 <= today.month <= 12 or today.month == 1
        year = today.year - int(today.month == 1)
        current = Term.objects.create(
            title=("Осень " if autumn else "Весна ") + str(year),
            start=monday - timedelta(weeks=12),
            deadline=monday - timedelta(weeks=13),
            seed=120,
            published=True,
        )
        future = Term.objects.create(
            title=("Весна " if autumn else "Осень ") + str(year + int(autumn)),
            start=monday + timedelta(weeks=7),
            deadline=today + timedelta(days=21),
            seed=2027,
        )
        faculties = [
            Faculty.objects.create(title=t)
            for t in [
                "Информационные технологии",
                "Экономика",
                "Управление",
                "Юриспруденция",
                "Психология",
                "Лингвистика",
                "Реклама",
                "Финансы",
            ]
        ]
        cohorts = Cohort.objects.bulk_create(
            [
                Cohort(
                    faculty=faculties[i % 8],
                    year=i % 3 + 1,
                    code=f"{['ПИ', 'ЭК', 'МН', 'ЮР', 'ПС', 'ЛН', 'РК', 'ФН'][i % 8]}-{i % 3 + 1}{i // 8 + 1:02}",
                )
                for i in range(240)
            ]
        )

        def name():
            sex = rng.randrange(2)
            return rng.choice(FIRST[sex]) + " " + rng.choice(LAST) + ("а" if sex else "")

        def account(role):
            return User.objects.create_user(role, password=None)

        teachers = Person.objects.bulk_create(
            [Person(number=f"T{i + 1:03}", name=name(), role="teacher") for i in range(60)]
        )
        teachers[0].name = "Алексей Волков"
        teachers[0].account = account("teacher")
        teachers[0].save()
        admin = Person.objects.create(
            number="A001", name="Елена Белова", role="admin", account=account("admin")
        )
        people = Person.objects.bulk_create(
            [
                Person(
                    number=f"S{100001 + i}",
                    name=name(),
                    role="student",
                    cohort=cohorts[i // 25],
                    adapted=i >= 5000,
                )
                for i in range(6000)
            ]
        )
        student = people[0]
        student.name, student.account = "Илья Соколов", account("student")
        student.save()
        groups = [[], []]
        for j, (title, desc, icon, room, prefix) in enumerate(COURSES):
            c = Course.objects.create(
                title=title,
                description=desc,
                icon=icon,
                adaptive=j >= 10,
                level="Щадящий" if j >= 10 else ("Средний" if j in [3, 6, 9] else "Базовый"),
            )
            for k in range(5):
                venue = Room.objects.create(name=room + " № " + str(k + 1), capacity=36)
                for n in range(4):
                    slot = ((k * 4 + n) * 7 + 7) % 15
                    for t, term in enumerate([current, future]):
                        groups[t].append(
                            Section(
                                term=term,
                                room=venue,
                                teacher=teachers[j * 5 + k],
                                code=f"{prefix}-{k * 4 + n + 1:02}",
                                slots=[slot, slot + 15],
                                course=c,
                                capacity=30,
                            )
                        )
        for t in range(2):
            Section.objects.bulk_create(groups[t])
        forbidden = {}
        for i, c in enumerate(cohorts):
            free = set(groups[0][i].slots) | {7, 22}
            forbidden[c.id] = set(rng.sample(sorted(set(range(30)) - free), 5))
        Block.objects.bulk_create(
            [
                Block(cohort_id=c, term=term, slot=x)
                for c in forbidden
                for x in forbidden[c]
                for term in (current, future)
            ]
        )
        Enrollment.objects.bulk_create(
            [
                Enrollment(student=p, section=groups[0][i // 25], term=current)
                for i, p in enumerate(people)
            ]
        )
        apps = Application.objects.bulk_create(
            [Application(student=p, term=future) for p in people[1:5501]]
        )
        choices = []
        for app in apps:
            p = app.student
            usable = [
                g
                for g in groups[1]
                if (not p.adapted or g.course.adaptive)
                and not forbidden[p.cohort_id].intersection(g.slots)
            ]
            # Неравномерный спрос на популярные секции
            if rng.random() < 0.35:
                usable = usable[: max(5, len(usable) // 4)]
            for r, g in enumerate(rng.sample(usable, rng.choice([1, 2, 3, 3]))):
                choices.append(Preference(application=app, section=g, rank=r + 1))
        Preference.objects.bulk_create(choices)
        s1 = Standard.objects.create(name="Прыжок с места", unit="см", target=185)
        s2 = Standard.objects.create(name="Планка", unit="с", target=60)
        Standard.objects.create(name="Бег на 100 м", unit="с", target=16, higher=False)
        Lesson.objects.bulk_create([lesson for g in groups[1] for lesson in schedule(g)])
        for i, g in enumerate(groups[0]):
            lessons = Lesson.objects.bulk_create(list(schedule(g)))
            marks, results = [], []
            for n, lesson in enumerate(lessons):
                if lesson.day >= today:
                    break
                for p in people[i * 25 : i * 25 + 25]:
                    status = rng.choices(["present", "late", "absent", "excused"], [82, 5, 9, 4])[0]
                    if p == student:
                        status = {3: "absent", 14: "excused", 19: "absent", 9: "late"}.get(
                            n, "present"
                        )
                    marks.append(Attendance(lesson=lesson, student=p, status=status))
                    if n in [5, 11, 17, 23] and status in ["present", "late"]:
                        for standard, value in [
                            (s1, 152 + p.id % 43 + n * 2),
                            (s2, 32 + p.id % 22 + n * 2),
                        ]:
                            results.append(
                                Result(
                                    lesson=lesson,
                                    student=p,
                                    standard=standard,
                                    value=value + rng.randint(-3, 3),
                                )
                            )
            Attendance.objects.bulk_create(marks)
            Result.objects.bulk_create(results)
        for title, body, sender in [
            (
                "Результаты обновлены",
                "В личном кабинете доступны результаты контрольных упражнений.",
                None,
            ),
            (
                "Открыта запись на элективы",
                "Выберите до трёх групп и расставьте их по приоритету до "
                + future.deadline.strftime("%d.%m.%Y")
                + ".",
                None,
            ),
            (
                "Подготовка к занятию",
                "На следующей тренировке отработаем технику старта. Возьмите сменную обувь и воду.",
                teachers[0],
            ),
        ]:
            Message.objects.create(recipient=student, sender=sender, title=title, body=body)
        Audit.objects.create(
            actor=admin,
            action="Создан учебный поток",
            detail="6 000 студентов, 240 академических групп",
        )
        self.stdout.write("Готово. 6000 студентов, 480 секций в двух семестрах.")
