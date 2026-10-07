import uuid
from django.db import models
from django.utils import timezone
from accounts.models import User
from jobs.models import Job


class PaymentMethod(models.TextChoices):
    ECOCASH = "ecocash", "EcoCash"
    CASH = "cash", "Cash"
    INNBUCKS = "innbucks", "InnBucks"
    TRANSFER = "transfer", "Bank Transfer"


class PaymentStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class Invoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice_number = models.CharField(max_length=50, unique=True, db_index=True)
    job = models.OneToOneField(Job, on_delete=models.CASCADE, related_name="invoice")
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="invoices")
    
    # Financial breakdown snapshot
    callout_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    labor_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    spares_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    total_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)

    payment_method = models.CharField(
        max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.ECOCASH
    )
    payment_reference = models.CharField(max_length=100, blank=True, default="")
    is_paid = models.BooleanField(default=True)
    paid_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.invoice_number} - Job {self.job_id} (${self.total_amount})"

    @classmethod
    def generate_invoice_number(cls):
        year = timezone.now().year
        count = cls.objects.filter(invoice_number__startswith=f"INV-{year}").count() + 1
        return f"INV-{year}-{count:04d}"
