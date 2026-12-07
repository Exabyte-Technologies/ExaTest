import os, uuid
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.hashers import make_password
from exams.models import Teacher, Test, TestVersion, Roster, Student, Delivery
from exams.seb import make_settings, config_key


class Command(BaseCommand):
    help = "Create labelled local demo data; never runs automatically."

    def add_arguments(self, parser):
        parser.add_argument("--expanded", action="store_true", help="Also create a labelled practice delivery for all 22 question types.")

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
        if options["expanded"]:
            from exams.question_examples import examples
            from exams.models import Media, AuthorAsset
            from exams.domain import validate_questions
            from django.core.files.base import ContentFile
            from PIL import Image, ImageDraw
            from pypdf import PdfWriter
            import io
            test, created = Test.objects.get_or_create(owner=teacher, title="Expanded question practice", defaults={"description": "Local demonstration of all 22 formats. This practice delivery does not require SEB."})
            if created:
                image = Image.new("RGB", (800, 440), "#f8f4ed")
                pen = ImageDraw.Draw(image)
                pen.rectangle((160,88,320,176), fill="#27834a")
                pen.text((175,118), "Accepted region", fill="white")
                pen.text((35,35), "Practice diagram: place a marker in the green rectangle", fill="#211d19")
                stream = io.BytesIO(); image.save(stream,"JPEG")
                media = Media(test=test); media.file.save(f"{media.pk}.jpg",ContentFile(stream.getvalue()))
                writer=PdfWriter(); writer.add_blank_page(width=400,height=550)
                stream=io.BytesIO(); writer.write(stream)
                reference=AuthorAsset(test=test,name="Practice reference.pdf",pages=1,size=len(stream.getvalue()))
                reference.file.save(f"{reference.pk}.pdf",ContentFile(stream.getvalue()))
                expanded=[]
                for kind,(q, _) in examples().items():
                    q["prompt"] = {"cloze":"Complete the paragraph about the solar system.","dropdown":"Choose the closest planet to the Sun.","ordering":"Arrange planets from closest to farthest from the Sun.","hotspot":"Place a marker in the green rectangle.","matching":"Connect the country with its capital.","file_upload":"Upload a short document explaining your answer.","likert":"Rate the following statement.","table":"Complete the cells: a planet and a number close to twelve.","classification":"Classify each planet using the categories.","hot_text":"Select the word red.","drawing":"Draw a plant and label its parts.","coding":"Write a program that prints 42, then run it.","audio":"Record a short explanation of photosynthesis.","video":"Record a short demonstration.","slider":"How confident are you about this topic?"}[kind]
                    if kind=="hotspot": q["image"]=f"/api/v1/media/{media.pk}"
                    if kind=="drawing": q["config"]["background"]=f"/api/v1/media/{media.pk}"; q["config"]["background_alt"]="A green rectangle on a blank grid"
                    if kind in ("likert","slider"): q["grading_mode"]="ungraded";q["points"]=0
                    expanded.append(q)
                qs=[*questions,*expanded]
                qs[6]["reference_pdf"]=f"/api/v1/assets/{reference.pk}"
                validate_questions(qs,publish=True)
                test.questions=qs;test.save()
                version=TestVersion.objects.create(test=test,number=1,payload={"title":test.title,"description":test.description,"questions":qs})
                delivery=Delivery.objects.create(owner=teacher,version=version,title="Expanded formats practice",entry_mode="both",roster=roster,seb_required=False,duration_minutes=120)
                delivery.seb_settings,_=make_settings(delivery);delivery.config_key=config_key(delivery.seb_settings);delivery.save()
            else:
                delivery=Delivery.objects.filter(version__test=test).first()
            self.stdout.write(f"Expanded practice: /join/{delivery.pk}" if delivery else "Expanded draft already exists.")
        self.stdout.write(
            "Demo ready. Teacher: teacher@example.com / ExampleTeacher!28"
        )
        self.stdout.write("Student: example-student / ExampleStudent!28")
