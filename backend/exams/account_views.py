"""Teacher self-service account settings and one-time credential exports."""

import secrets
from django.conf import settings
from django.contrib.auth import password_validation, update_session_auth_hash
from django.contrib.auth.hashers import make_password
from django.core import signing
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.response import Response
from .models import Teacher, Student
from .views import teacher, text, roster_for, identifier, audit


def account_data(user):
    return {
        "name": user.first_name,
        "email": user.email,
        "pending_email": user.pending_email,
    }


@api_view(["GET", "PATCH"])
def account(request):
    user = teacher(request)
    if request.method == "GET":
        return Response(account_data(user))
    action = request.data.get("action")
    if action == "name":
        user.first_name = text(request.data.get("name"), "Name", 100)
        user.save(update_fields=["first_name"])
    elif action in ("password", "email", "cancel_email"):
        if not user.check_password(request.data.get("current_password", "")):
            raise PermissionDenied("Enter your current password.")
        if action == "password":
            password = request.data.get("password", "")
            if password != request.data.get("confirmation"):
                raise ValidationError("The new passwords do not match.")
            password_validation.validate_password(password, user)
            user.set_password(password)
            user.save(update_fields=["password"])
            update_session_auth_hash(request, user)
        elif action == "cancel_email":
            user.pending_email = ""
            user.email_change_generation += 1
            user.save(update_fields=["pending_email", "email_change_generation"])
        else:
            email = text(request.data.get("email"), "Email", 254).lower()
            validate_email(email)
            if email == user.email or Teacher.objects.filter(email=email).exists():
                raise ValidationError("Choose a different available email address.")
            # Commit only after successful transport; a failed send preserves the old request.
            generation = user.email_change_generation + 1
            token = signing.dumps(
                {
                    "id": user.pk,
                    "email": email,
                    "generation": generation,
                    "old": user.email,
                },
                salt="change-email",
            )
            try:
                send_mail(
                    "Confirm your ExaTest email change",
                    f"Confirm your new login email: {settings.PUBLIC_ORIGIN}/account/verify-email?token={token}\nThis link expires in 24 hours. Your current login continues to work until confirmation.",
                    settings.DEFAULT_FROM_EMAIL,
                    [email],
                )
            except Exception:
                return Response(
                    {
                        "detail": "The verification email could not be sent. Your current login is unchanged."
                    },
                    status=503,
                )
            user.pending_email = email
            user.email_change_generation = generation
            user.save(update_fields=["pending_email", "email_change_generation"])
    else:
        raise ValidationError("Unknown account setting.")
    audit(user, "account." + action, user.pk)
    return Response(account_data(user))


@api_view(["POST"])
@permission_classes([AllowAny])
def confirm_email(request):
    try:
        payload = signing.loads(
            request.data.get("token", ""), salt="change-email", max_age=86400
        )
        with transaction.atomic():
            user = Teacher.objects.select_for_update().get(
                pk=payload["id"],
                email=payload["old"],
                pending_email=payload["email"],
                email_change_generation=payload["generation"],
            )
            user.email = user.username = user.pending_email
            user.pending_email = ""
            user.email_change_generation += 1
            user.save(
                update_fields=[
                    "email",
                    "username",
                    "pending_email",
                    "email_change_generation",
                ]
            )
            audit(user, "account.email_confirm", user.pk)
    except (
        signing.BadSignature,
        Teacher.DoesNotExist,
        KeyError,
        TypeError,
        IntegrityError,
    ):
        raise ValidationError(
            "This email-change link is invalid, expired, or the address is unavailable."
        )
    return Response({"ok": True})


@api_view(["POST"])
def reset_batch(request, pk):
    user = teacher(request)
    roster = roster_for(user, pk)
    from .access import require
    require(user, roster, "reset_passwords")
    ids = request.data.get("student_ids")
    if not isinstance(ids, list) or not 1 <= len(ids) <= 200:
        raise ValidationError("Select between 1 and 200 student accounts.")
    ids = set(identifier(value) for value in ids)
    if request.data.get("confirm_shared_reset") is not True:
        raise ValidationError(
            "Confirm that replacement passwords affect these shared accounts in every roster."
        )
    credentials = []
    with transaction.atomic():
        rows = list(
            Student.objects.select_for_update(of=("self",))
            .filter(pk__in=ids, rosters=roster)
            .order_by("pk")
        )
        if len(rows) != len(ids):
            raise PermissionDenied("Every selected student must belong to this roster.")
        for student in rows:
            password = secrets.token_urlsafe(10)
            student.password = make_password(password)
            student.save(update_fields=["password"])
            credentials.append(
                {
                    "id": str(student.pk),
                    "first_name": student.first_name,
                    "last_name": student.last_name,
                    "username": student.username,
                    "password": password,
                }
            )
            audit(user, "student.reset_password", student.pk)
    result = Response({"credentials": credentials})
    result["Cache-Control"] = "no-store"
    return result
