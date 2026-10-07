from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db.models import Avg
import uuid
from accounts.models import User
from mechanics.models import Mechanic
from vehicles.models import Vehicle




class Job(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        ASSIGNED = "assigned", "Assigned"      # admin has picked a mechanic
        OFFERING = "offering", "Offering"      # legacy / future auto-dispatch
        ACCEPTED = "accepted", "Accepted"      # mechanic confirmed en-route
        EN_ROUTE = "en_route", "En Route"
        DIAGNOSING = "diagnosing", "Diagnosing" # mechanic arrived & inspecting on site
        QUOTED = "quoted", "Quoted"            # admin sent quotation, awaiting customer payment
        PAID = "paid", "Paid"                  # payment received & invoice issued, green light to work
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    class JobType(models.TextChoices):
        REPAIR = "repair", "Repair / Breakdown"
        SERVICE = "service", "Scheduled Service"

    class ServiceType(models.TextChoices):
        INTERIM = "interim", "Interim (Minor) Service"
        FULL = "full", "Full (Standard) Service"
        MAJOR = "major", "Major Service"

    class SparesHandling(models.TextChoices):
        CUSTOMER_SUPPLIED = "customer_supplied", "Customer Supplies Parts"
        COMPANY_SUPPLIED = "company_supplied", "We Source the Parts"
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="jobs_requested")
    mechanic = models.ForeignKey(Mechanic, null=True, blank=True, on_delete=models.SET_NULL, related_name="jobs_assigned")
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="jobs")
    issue_description = models.TextField(blank=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6,
        null=True, blank=True,
        help_text="Required for repair/roadside jobs; optional for scheduled service"
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6,
        null=True, blank=True,
        help_text="Required for repair/roadside jobs; optional for scheduled service"
    )

    # --- Job type classification ---
    job_type = models.CharField(
        max_length=10,
        choices=JobType.choices,
        default=JobType.REPAIR,
        help_text="repair = breakdown/on-demand; service = scheduled maintenance"
    )
    # Only populated when job_type == 'service'
    service_type = models.CharField(
        max_length=10,
        choices=ServiceType.choices,
        null=True, blank=True,
        help_text="Which tier of service the customer is booking"
    )
    # Only populated when job_type == 'service'
    spares_handling = models.CharField(
        max_length=20,
        choices=SparesHandling.choices,
        null=True, blank=True,
        help_text="Whether the company sources parts or the customer brings their own"
    )

    # --- On-site Diagnosis & Quotation ---
    diagnosis_notes = models.TextField(blank=True)
    spares_needed = models.JSONField(default=list, blank=True)
    callout_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    labor_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    spares_total = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    total_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)

    # --- Payment & Invoice ---
    payment_method = models.CharField(max_length=30, blank=True, default="")
    payment_reference = models.CharField(max_length=100, blank=True, default="")
    invoice_number = models.CharField(max_length=50, blank=True, default="")

    # --- Legacy / Completion parts ---
    mechanic_notes = models.TextField(blank=True)
    spares_bought = models.JSONField(default=list, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    requested_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    en_route_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    diagnosed_at = models.DateTimeField(null=True, blank=True)
    quoted_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)      # in_progress
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)


class JobOffer(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        EXPIRED = "expired", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey("jobs.Job", on_delete=models.CASCADE, related_name="offers")
    mechanic = models.ForeignKey(Mechanic, on_delete=models.CASCADE, related_name="job_offers")
    ring = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    distance_km = models.DecimalField(max_digits=6, decimal_places=2)
    offered_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        unique_together = ("job", "mechanic", "ring")


class JobReview(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.OneToOneField(Job, on_delete=models.CASCADE, related_name="review")
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reviews_given")
    mechanic = models.ForeignKey(Mechanic, on_delete=models.CASCADE, related_name="reviews_received")
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="Rating from 1 to 5 stars",
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Review for Job {self.job_id} ({self.rating}★)"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Recalculate average rating for the mechanic
        avg_rating = JobReview.objects.filter(mechanic=self.mechanic).aggregate(
            Avg("rating")
        )["rating__avg"]
        if avg_rating is not None:
            self.mechanic.rating = round(avg_rating, 2)
            self.mechanic.save(update_fields=["rating"])


class JobFinding(models.Model):
    class Severity(models.TextChoices):
        CRITICAL = "critical", "Critical / Safety Risk"
        RECOMMENDED = "recommended", "Recommended Service"
        ADVISORY = "advisory", "Advisory / Monitor"

    class CustomerStatus(models.TextChoices):
        PENDING = "pending", "Pending Customer Approval"
        APPROVED = "approved", "Approved by Customer"
        DECLINED = "declined", "Declined by Customer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="findings")
    reported_by = models.ForeignKey(
        Mechanic, on_delete=models.CASCADE, related_name="findings_reported"
    )
    title = models.CharField(max_length=150)
    severity = models.CharField(
        max_length=20, choices=Severity.choices, default=Severity.RECOMMENDED
    )
    description = models.TextField()
    estimated_cost = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    photo = models.FileField(upload_to="job_findings/", blank=True, null=True)
    customer_status = models.CharField(
        max_length=20,
        choices=CustomerStatus.choices,
        default=CustomerStatus.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.severity}] {self.title} (Job {self.job_id})"