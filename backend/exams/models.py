import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.db.models import Q


class Teacher(AbstractUser):
    username = models.CharField(max_length=254, unique=True)
    email = models.EmailField(unique=True)
    verified = models.BooleanField(default=False)
    pending_email = models.EmailField(blank=True)
    email_change_generation = models.PositiveIntegerField(default=0)


class Roster(models.Model):
    owner = models.ForeignKey(Teacher, on_delete=models.PROTECT)
    title = models.CharField(max_length=180)
    students = models.ManyToManyField("Student", related_name="rosters")
    created_at = models.DateTimeField(auto_now_add=True)


class RosterShare(models.Model):
    roster = models.ForeignKey(Roster, on_delete=models.CASCADE, related_name="shares")
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE)
    role = models.CharField(
        max_length=10, choices=[("view", "View"), ("manage", "Manage")]
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["roster", "teacher"], name="unique_roster_share"
            )
        ]


class Student(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(max_length=80, unique=True)
    password = models.CharField(max_length=256)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    active = models.BooleanField(default=True)


class Test(models.Model):
    owner = models.ForeignKey(Teacher, on_delete=models.PROTECT)
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    questions = models.JSONField(default=list)
    archived = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)


class TestShare(models.Model):
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="shares")
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=[("view", "View"), ("edit", "Edit")])

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["test", "teacher"], name="unique_test_share"
            )
        ]


class TestVersion(models.Model):
    test = models.ForeignKey(Test, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    payload = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["test", "number"], name="unique_test_version"
            )
        ]


class Delivery(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(Teacher, on_delete=models.PROTECT)
    version = models.ForeignKey(TestVersion, on_delete=models.PROTECT)
    title = models.CharField(max_length=180)
    roster = models.ForeignKey(Roster, null=True, blank=True, on_delete=models.PROTECT)
    entry_mode = models.CharField(max_length=12, default="both")
    fields = models.JSONField(default=list)
    seb_required = models.BooleanField(default=True)
    seb_verification_mode = models.CharField(
        max_length=10,
        default="strict",
        choices=[("config", "Automatic"), ("strict", "Strict")],
    )
    seb_options = models.JSONField(default=dict)
    seb_config_revision = models.PositiveIntegerField(default=1)
    seb_settings = models.JSONField(default=dict)
    config_key = models.CharField(max_length=64, blank=True)
    browser_keys = models.JSONField(default=list)
    duration_minutes = models.PositiveIntegerField(default=45)
    timing_mode = models.CharField(max_length=10, default="timed")
    timer_warning_minutes = models.PositiveIntegerField(default=5)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    max_attempts = models.PositiveIntegerField(default=1)
    released = models.BooleanField(default=False)
    show_answers = models.BooleanField(default=False)
    closed = models.BooleanField(default=False)
    allow_early_submission = models.BooleanField(default=True)
    start_mode = models.CharField(
        max_length=12, default="independent",
        choices=[("independent", "Independent"), ("unified", "Unified")],
    )
    unified_started_at = models.DateTimeField(null=True)
    shared_deadline = models.DateTimeField(null=True)
    class_paused_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Allowance(models.Model):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE)
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    max_attempts = models.PositiveIntegerField(default=1)
    extra_minutes = models.PositiveIntegerField(default=0)
    untimed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["delivery", "student"], name="unique_allowance"
            )
        ]


class VisibleAttemptManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class Attempt(models.Model):
    objects = VisibleAttemptManager()
    all_objects = models.Manager()
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    delivery = models.ForeignKey(
        Delivery, on_delete=models.PROTECT, related_name="attempts"
    )
    student = models.ForeignKey(Student, null=True, on_delete=models.PROTECT)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    information = models.JSONField(default=dict)
    recovery_hash = models.CharField(max_length=256)
    session_key = models.CharField(max_length=64)
    answers = models.JSONField(default=dict)
    flags = models.JSONField(default=list)
    grades = models.JSONField(default=dict)
    submission_version = models.PositiveIntegerField(default=1)
    grading_revision = models.PositiveIntegerField(default=0)
    teacher_markings = models.JSONField(default=dict)
    private_notes = models.JSONField(default=dict)
    teacher_review_flags = models.JSONField(default=list)
    results_withheld = models.BooleanField(default=False)
    essay_documents = models.JSONField(default=dict)
    annotations = models.JSONField(default=dict)
    timing_mode = models.CharField(max_length=10, default="timed")
    paused_at = models.DateTimeField(null=True)
    retake_credits = models.PositiveIntegerField(default=0)
    saved_at = models.DateTimeField(null=True)
    saved_remaining = models.DurationField(null=True)
    saved_from_phase = models.CharField(max_length=12, default="running")
    checkpoint_due_at = models.DateTimeField(null=True)
    checkpoint_confirmed = models.BooleanField(default=False)
    resume_released = models.BooleanField(default=False)
    resume_available_at = models.DateTimeField(null=True)
    resume_generation = models.PositiveIntegerField(default=0)
    resume_digest = models.CharField(max_length=64, blank=True)
    resume_expires_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    deleted_from_status = models.CharField(max_length=12, blank=True)
    status = models.CharField(max_length=12, default="running")
    revision = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    deadline = models.DateTimeField(null=True)
    hard_close_at = models.DateTimeField(null=True)
    accommodation_minutes = models.PositiveIntegerField(default=0)
    individually_paused = models.BooleanField(default=False)
    paused_time = models.DurationField(null=True)
    control_revision = models.PositiveIntegerField(default=0)
    hand_raised_at = models.DateTimeField(null=True)
    last_contact = models.DateTimeField(null=True)
    battery_level = models.PositiveSmallIntegerField(null=True)
    battery_charging = models.BooleanField(null=True)
    battery_seen_at = models.DateTimeField(null=True)
    battery_warning = models.PositiveSmallIntegerField(default=0)
    last_seen = models.DateTimeField(auto_now=True)
    submitted_at = models.DateTimeField(null=True)
    blocked = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["delivery", "student"],
                condition=Q(status__in=("waiting", "running", "saving", "saved"), student__isnull=False, deleted_at__isnull=True),
                name="one_active_student_attempt",
            )
        ]
        indexes = [models.Index(fields=["status", "deadline"])]


class SubmissionHistory(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="history")
    version = models.PositiveIntegerField()
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["attempt", "version"], name="unique_submission_version")]


class GradingSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(Teacher, on_delete=models.CASCADE)
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE)
    anonymous = models.BooleanField(default=False)
    attempt_order = models.JSONField(default=list)
    candidates = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class ExportJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(Teacher, on_delete=models.CASCADE)
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, default="reports")
    format = models.CharField(max_length=12, default="combined")
    status = models.CharField(max_length=12, default="queued")
    snapshot = models.JSONField(default=list)
    processed = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(default=0)
    file = models.FileField(upload_to="exports/", blank=True)
    error = models.CharField(max_length=400, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField()
    cancel_requested = models.BooleanField(default=False)


class ProctorEvent(models.Model):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE)
    attempt = models.ForeignKey(Attempt, null=True, on_delete=models.CASCADE)
    request_id = models.UUIDField()
    kind = models.CharField(max_length=24)
    payload = models.JSONField(default=dict)
    deleted_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["delivery", "request_id"], name="unique_proctor_request"
            )
        ]
        indexes = [models.Index(fields=["delivery", "kind", "-id"])]


class Media(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    test = models.ForeignKey(Test, on_delete=models.CASCADE)
    file = models.ImageField(upload_to="questions/%Y/%m/")


class AuthorAsset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    test = models.ForeignKey(Test, on_delete=models.CASCADE)
    file = models.FileField(upload_to="references/%Y/%m/")
    name = models.CharField(max_length=200)
    size = models.PositiveBigIntegerField(default=0)
    pages = models.PositiveIntegerField(default=0)
    preview_state = models.CharField(max_length=12, default="pending")
    preview_files = models.JSONField(default=list)
    preview_error = models.CharField(max_length=400, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ResponseAsset(models.Model):
    """Private, attempt-owned attachment and its resumable upload session."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="response_assets")
    question_id = models.UUIDField()
    kind = models.CharField(max_length=12)
    source = models.CharField(max_length=12, default="upload")
    name = models.CharField(max_length=200)
    mime = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=12, default="uploading")
    byte_limit = models.PositiveBigIntegerField()
    received = models.PositiveBigIntegerField(default=0)
    next_part = models.PositiveIntegerField(default=0)
    file = models.FileField(upload_to="responses/%Y/%m/", blank=True)
    playback = models.FileField(upload_to="playback/%Y/%m/", blank=True)
    duration = models.FloatField(null=True)
    error = models.CharField(max_length=400, blank=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ResponsePart(models.Model):
    upload = models.ForeignKey(ResponseAsset, on_delete=models.CASCADE, related_name="parts")
    number = models.PositiveIntegerField()
    size = models.PositiveIntegerField()
    digest = models.CharField(max_length=64)
    file = models.FileField(upload_to="upload-parts/%Y/%m/")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["upload", "number"], name="unique_response_part")]


class CodeRun(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attempt = models.ForeignKey(Attempt, null=True, on_delete=models.CASCADE, related_name="code_runs")
    teacher = models.ForeignKey(Teacher, null=True, on_delete=models.CASCADE)
    question_id = models.UUIDField()
    control_revision = models.PositiveIntegerField(default=0)
    source_hash = models.CharField(max_length=64)
    source = models.TextField()
    stdin = models.TextField(blank=True)
    language = models.JSONField()
    state = models.CharField(max_length=12, default="queued")
    result = models.JSONField(default=dict)
    claimed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["state", "created_at"])]


class AuditEvent(models.Model):
    actor = models.ForeignKey(Teacher, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100)
    resource = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)


class RateBucket(models.Model):
    key = models.CharField(max_length=100, primary_key=True)
    started_at = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)


class RecoveryTicket(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)


class AttemptCommand(models.Model):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE)
    request_id = models.UUIDField()
    payload = models.JSONField()
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["delivery", "request_id"], name="unique_attempt_command")]


class AccessGrant(models.Model):
    """One current access path per teacher/resource; pending offers live separately."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=12)
    resource = models.CharField(max_length=40)
    recipient = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name="access_grants")
    grantor = models.ForeignKey(Teacher, on_delete=models.PROTECT, related_name="issued_grants")
    parent = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="children")
    permissions = models.JSONField(default=list)
    active = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "resource", "recipient"], name="unique_access_grant")]


class ShareInvitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    grant = models.ForeignKey(AccessGrant, on_delete=models.CASCADE, related_name="invitations")
    grantor = models.ForeignKey(Teacher, on_delete=models.PROTECT)
    parent = models.ForeignKey(AccessGrant, null=True, on_delete=models.PROTECT, related_name="dependent_invitations")
    permissions = models.JSONField(default=list)
    revision = models.PositiveIntegerField()
    status = models.CharField(max_length=12, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)


class Notification(models.Model):
    recipient = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name="notifications")
    key = models.CharField(max_length=180)
    kind = models.CharField(max_length=30)
    title = models.CharField(max_length=220)
    body = models.CharField(max_length=600, blank=True)
    resource_kind = models.CharField(max_length=12, blank=True)
    resource = models.CharField(max_length=40, blank=True)
    invitation = models.ForeignKey(ShareInvitation, null=True, on_delete=models.CASCADE)
    required_permission = models.CharField(max_length=40, blank=True)
    read_at = models.DateTimeField(null=True)
    archived_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["recipient", "key"], name="unique_teacher_notification")]
        indexes = [models.Index(fields=["recipient", "-updated_at", "-id"])]
