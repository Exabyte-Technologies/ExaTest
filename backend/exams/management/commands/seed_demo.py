import os, uuid
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.hashers import make_password
from exams.models import Teacher, Test, TestVersion, Roster, Student, Delivery
from exams.seb import make_settings, config_key


class Command(BaseCommand):
    help = "Create labelled local demo data; never runs automatically."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo seeding requires DEBUG=1.")
        teacher, created = Teacher.objects.get_or_create(
            username="teacher@example.com",
            defaults={
                "email": "teacher@example.com",
                "first_name": "Alex",
                "verified": True,
            },
        )
        if created:
            teacher.set_password("ExampleTeacher!28")
            teacher.save()
        roster, _ = Roster.objects.get_or_create(owner=teacher, title="Example class")
        student, _ = Student.objects.get_or_create(
            username="example-student",
            defaults={
                "password": make_password("ExampleStudent!28"),
                "first_name": "Sam",
                "last_name": "Taylor",
            },
        )
        roster.students.add(student)
        questions = [
            {
                "id": str(uuid.uuid4()),
                "type": "mcq",
                "prompt": "Which planet is closest to the Sun?",
                "points": 1,
                "options": ["Venus", "Mercury", "Earth", "Mars"],
                "correct": [1],
            },
            {
                "id": str(uuid.uuid4()),
                "type": "multiple_select",
                "prompt": "Which of these are mammals?",
                "points": 2,
                "options": ["Dolphin", "Crocodile", "Bat", "Penguin"],
                "correct": [0, 2],
            },
            {
                "id": str(uuid.uuid4()),
                "type": "true_false",
                "prompt": "The Earth revolves around the Sun.",
                "points": 1,
                "options": ["True", "False"],
                "correct": [0],
            },
            {
                "id": str(uuid.uuid4()),
                "type": "blank",
                "prompt": "The process plants use to make food is called ____.",
                "points": 1,
                "accepted": ["photosynthesis"],
            },
            {
                "id": str(uuid.uuid4()),
                "type": "numerical",
                "prompt": "A rectangle is 5 cm long and 4 cm wide. What is its area in square centimetres?",
                "points": 2,
                "answer": "20",
                "tolerance": "0",
            },
            {
                "id": str(uuid.uuid4()),
                "type": "short",
                "prompt": "Describe one way a plant adapts to a dry environment.",
                "points": 2,
                "rubric": "Award points for an accurate adaptation and explanation.",
            },
            {
                "id": str(uuid.uuid4()),
                "type": "essay",
                "prompt": "Explain how a change in one part of an ecosystem can affect other organisms.",
                "points": 5,
                "rubric": "Consider scientific accuracy, causal reasoning and examples.",
            },
        ]
        for title, qs, description in [
            (
                "Science foundations",
                questions,
                "Read each question carefully. Review your answers before submitting.",
            ),
            (
                "A closer look at ecosystems",
                questions[-2:],
                "Explain your thinking using examples.",
            ),
            (
                "Quick check: the solar system",
                questions[:1],
                "A short knowledge check.",
            ),
        ]:
            test, created = Test.objects.get_or_create(
                owner=teacher,
                title=title,
                defaults={"questions": qs, "description": description},
            )
            if created and title == "Science foundations":
                v = TestVersion.objects.create(
                    test=test,
                    number=1,
                    payload={
                        "title": test.title,
                        "description": test.description,
                        "questions": qs,
                    },
                )
                d = Delivery.objects.create(
                    owner=teacher,
                    version=v,
                    title="Example science practice",
                    roster=roster,
                    entry_mode="both",
                    seb_required=False,
                    duration_minutes=30,
                )
                d.seb_settings, _ = make_settings(d)
                d.config_key = config_key(d.seb_settings)
                d.save()
        self.stdout.write(
            "Demo ready. Teacher: teacher@example.com / ExampleTeacher!28"
        )
        self.stdout.write("Student: example-student / ExampleStudent!28")
