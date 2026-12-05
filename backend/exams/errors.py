from rest_framework.views import exception_handler as drf_handler
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError as APIValidationError


def exception_handler(exc, context):
    if isinstance(exc, ValidationError):
        exc = APIValidationError(exc.messages)
    if isinstance(exc, IntegrityError):
        exc = APIValidationError(
            "This operation conflicts with an existing record. Refresh and try again."
        )
    return drf_handler(exc, context)
