import uuid

from django.conf import settings
from django.db import models


class MechanicApplication(models.Model):
    """
    A mechanic doesn't exist operationally until this is approved.
    Any logged-in user (regardless of their User.role) can submit one.
    """

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under review"
        NEEDS_INFO = "needs_info", "Needs more info"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    applicant = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mechanic_application"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)

    # --- Identity ---
    full_legal_name = models.CharField(max_length=150)
    id_document = models.FileField(upload_to="applications/id_docs/")

    # --- Competence ---
    years_experience = models.PositiveSmallIntegerField()
    certification_document = models.FileField(upload_to="applications/certs/", blank=True, null=True)
    specializations = models.JSONField(default=list)  # e.g. ["engine", "brakes", "electrical"]
    references = models.TextField(blank=True)

    # --- Legitimacy & liability (hard gates — see validate() in the serializer) ---
    insurance_document = models.FileField(upload_to="applications/insurance/")
    business_registration = models.FileField(upload_to="applications/business/", blank=True, null=True)
    background_check_consent = models.BooleanField(default=False)

    # --- Operational readiness ---
    service_area = models.CharField(max_length=255)
    has_own_tools = models.BooleanField(default=False)

    # --- Review trail ---
    reviewer_notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["submitted_at"]  # oldest first — fairness in the review queue

    def __str__(self):
        return f"{self.full_legal_name} — {self.status}"


class Mechanic(models.Model):
    """
    The operational profile — only created once a MechanicApplication is
    approved. This is what the (future) matching/dispatch logic queries.

    NOTE: a `current_job = models.ForeignKey("jobs.Job", ...)` field belongs
    here once the jobs app exists. Left out for now so migrations don't
    break on a model that doesn't exist yet.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mechanic_profile"
    )
    application = models.OneToOneField(
        MechanicApplication, on_delete=models.PROTECT, related_name="mechanic"
    )
    specializations = models.JSONField(default=list)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=5.0)
    is_available = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Mechanic: {self.user.username}"
