from django.db import models
from accounts.models import User
import uuid


class Vehicle(models.Model):
    """Vehicles registered by customers, linked to their accounts."""

    class ServiceType(models.TextChoices):
        INTERIM = "interim", "Interim (Minor) Service"
        FULL = "full", "Full (Standard) Service"
        MAJOR = "major", "Major Service"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='vehicles')
    color = models.CharField(max_length=50, null=True, blank=True)
    make = models.CharField(max_length=255)
    model = models.CharField(max_length=50)
    year = models.PositiveBigIntegerField()
    plate_number = models.CharField(max_length=20)
    vin = models.CharField(
        "VIN",
        max_length=17,
        blank=True,
        help_text="Vehicle identification number, if known — optional at signup"
    )

    # --- Service History ---
    last_service_date = models.DateField(
        null=True, blank=True,
        help_text="Date of the most recent service (any type)"
    )
    last_service_type = models.CharField(
        max_length=10,
        choices=ServiceType.choices,
        null=True, blank=True,
        help_text="Type of the most recent service performed"
    )
    last_service_mileage = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Odometer reading (km) at the time of the last service"
    )

    # --- Current Mileage (updated monthly by customer via popup) ---
    current_mileage = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Customer's most recently reported odometer reading"
    )
    mileage_updated_at = models.DateTimeField(
        null=True, blank=True,
        help_text="When the customer last reported their mileage"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Note: vehicles can have same plates but with different Users (resold/replated)
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.year} {self.make} {self.model} ({self.plate_number})"

    # --- Service Due Logic ---
    # Industry-standard service intervals in months
    SERVICE_INTERVALS = {
        ServiceType.INTERIM: 6,
        ServiceType.FULL: 12,
        ServiceType.MAJOR: 24,
    }

    def next_service_due_date(self):
        """
        Returns the date the next service of the same type is due,
        or None if we don't have enough info.
        """
        if not self.last_service_date or not self.last_service_type:
            return None
        from dateutil.relativedelta import relativedelta
        months = self.SERVICE_INTERVALS.get(self.last_service_type, 12)
        return self.last_service_date + relativedelta(months=months)

    def service_status(self):
        """
        Returns: 'overdue' | 'due_soon' | 'ok' | 'unknown'
        'due_soon' = within 30 days of due date
        """
        from datetime import date
        due = self.next_service_due_date()
        if due is None:
            return "unknown"
        today = date.today()
        delta = (due - today).days
        if delta < 0:
            return "overdue"
        elif delta <= 30:
            return "due_soon"
        return "ok"


class MileageLog(models.Model):
    """
    A time-series log of customer-reported mileage entries.
    One entry per monthly update. Gives us a history rather than
    overwriting a single number each time.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="mileage_logs")
    mileage = models.PositiveIntegerField(help_text="Odometer reading in km")
    logged_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-logged_at']

    def __str__(self):
        return f"{self.vehicle} — {self.mileage} km at {self.logged_at:%Y-%m-%d}"
