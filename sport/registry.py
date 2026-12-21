"""Сверка с реестром деканата и выдача одноразовых кодов."""

import re
from datetime import timedelta
from hashlib import sha256
from secrets import choice, compare_digest

from django.db import transaction
from django.utils import timezone

from .models import Audit, Person
from .services import require

INVALID = "Проверьте номер билета и код. Если они верны, обратитесь в деканат."
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LIFETIME = timedelta(hours=24)


def ticket_number(value):
    # Номера храним как строки, чтобы сохранить начальные нули.
    number = value.strip() if isinstance(value, str) else ""
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{2,19}", number):
        return ""
    return number.upper()


def digest(code):
    return sha256(code.encode("ascii")).hexdigest()


def activation_state(student):
    if student.account_id:
        return "active"
    if not student.cohort_id:
        return "incomplete"
    if not student.activation_until:
        return "new"
    return "issued" if student.activation_until > timezone.now() else "expired"


@transaction.atomic
def manage_code(actor, student_id, *, revoke=False):
    require(actor.role == "admin")
    student = Person.objects.select_for_update().get(pk=student_id, role="student")
    require(student.cohort_id, "В реестре не указана академическая группа")
    require(not student.account_id, "У студента уже есть аккаунт")
    if revoke:
        require(student.activation_hash, "Действующего кода нет")
        student.activation_hash = ""
        student.activation_until = None
        result = {"ok": True}
    else:
        # 20 независимых символов из 32. В базе остаётся только отпечаток.
        raw = "".join(choice(ALPHABET) for _ in range(20))
        student.activation_hash = digest(raw)
        student.activation_until = timezone.now() + LIFETIME
        result = {
            "code": "-".join(raw[i : i + 5] for i in range(0, 20, 5)),
            "expires": student.activation_until,
            "number": student.number,
            "name": student.name,
            "cohort": student.cohort.code,
        }
    student.save(update_fields=["activation_hash", "activation_until"])
    Audit.objects.create(
        actor=actor,
        action="Код отозван" if revoke else "Выдан код активации",
        detail=student.number,
    )
    return result


def verified_student(data, *, lock=False):
    number = ticket_number(data.get("number"))
    value = data.get("code")
    require(number and isinstance(value, str) and value.isascii() and len(value) <= 64, INVALID)
    code = value.strip().replace("-", "").replace(" ", "").upper()
    require(len(code) == 20 and all(c in ALPHABET for c in code), INVALID)
    candidates = Person.objects.filter(
        number=number,
        role="student",
        account__isnull=True,
        cohort__isnull=False,
    )
    if lock:
        candidates = candidates.select_for_update()
    student = candidates.first()
    expected = student.activation_hash if student and student.activation_hash else "0" * 64
    require(
        compare_digest(expected, digest(code))
        and student
        and activation_state(student) == "issued",
        INVALID,
    )
    return student
