import getpass
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.password_validation import validate_password
from exams.models import Teacher


class Command(BaseCommand):
    help = "Create the first verified operator account; password is read securely."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        if Teacher.objects.filter(email=email).exists():
            raise CommandError("An account with that email already exists.")
        password = getpass.getpass("Admin password: ")
        validate_password(password)
        Teacher.objects.create_superuser(
            username=email,
            email=email,
            password=password,
            verified=True,
            first_name="Administrator",
        )
        self.stdout.write("Verified operator created.")
