from django.contrib import admin
from .models import Invoice


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        "invoice_number",
        "job",
        "customer",
        "total_amount",
        "payment_method",
        "is_paid",
        "paid_at",
    )
    search_fields = ("invoice_number", "customer__username", "payment_reference")
    list_filter = ("payment_method", "is_paid", "created_at")
