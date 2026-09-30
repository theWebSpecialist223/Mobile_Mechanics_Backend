from django.db import models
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
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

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

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    requested_at = models.DateTimeField(auto_now_add=True) # same moment as created_at, but semantically "when customer requested"
    updated_at = models.DateTimeField(auto_now=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    en_route_at = models.DateTimeField(null=True, blank=True)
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