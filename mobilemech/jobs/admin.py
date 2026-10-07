from django.contrib import admin
from django.utils import timezone
from .models import Job, JobOffer, JobFinding, JobReview
from accounts.tasks import send_push_notification
from .views import STATUS_MESSAGES


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = (
        "id_short",
        "customer",
        "mechanic",
        "vehicle",
        "job_type",
        "status",
        "requested_at",
        "en_route_at",
        "started_at",
        "completed_at",
    )
    list_filter = ("status", "job_type", "service_type", "spares_handling", "requested_at")
    search_fields = (
        "id",
        "customer__username",
        "customer__phone_number",
        "customer__email",
        "mechanic__user__username",
        "issue_description",
    )
    readonly_fields = (
        "id",
        "requested_at",
        "updated_at",
        "accepted_at",
        "en_route_at",
        "started_at",
        "completed_at",
        "cancelled_at",
        "mechanic_notes",
        "spares_bought",
    )
    actions = [
        "mark_en_route",
        "mark_in_progress",
        "mark_completed",
        "mark_cancelled",
    ]

    fieldsets = (
        ("General Information", {
            "fields": ("id", "customer", "mechanic", "vehicle", "issue_description")
        }),
        ("Location", {
            "fields": ("latitude", "longitude")
        }),
        ("Classification", {
            "fields": ("job_type", "service_type", "spares_handling")
        }),
        ("Mechanic Completion Report", {
            "fields": ("mechanic_notes", "spares_bought")
        }),
        ("Status & Lifecycle", {
            "fields": (
                "status",
                "requested_at",
                "accepted_at",
                "en_route_at",
                "started_at",
                "completed_at",
                "cancelled_at",
                "updated_at",
            )
        }),
    )

    def id_short(self, obj):
        return str(obj.id)[:8] + "..."
    id_short.short_description = "Job ID"

    def save_model(self, request, obj, form, change):
        if change and "status" in form.changed_data:
            now = timezone.now()
            if obj.status == Job.Status.ASSIGNED and not obj.accepted_at:
                obj.accepted_at = now
            elif obj.status == Job.Status.EN_ROUTE and not obj.en_route_at:
                obj.en_route_at = now
            elif obj.status == Job.Status.IN_PROGRESS and not obj.started_at:
                obj.started_at = now
            elif obj.status == Job.Status.COMPLETED and not obj.completed_at:
                obj.completed_at = now
            elif obj.status == Job.Status.CANCELLED and not obj.cancelled_at:
                obj.cancelled_at = now

            # Send push notification for status changes
            if obj.status in STATUS_MESSAGES:
                title, body = STATUS_MESSAGES[obj.status]
                send_push_notification.delay(str(obj.customer_id), title, body, {"job_id": str(obj.id)})

        super().save_model(request, obj, form, change)

    @admin.action(description="Mark selected jobs as En Route")
    def mark_en_route(self, request, queryset):
        now = timezone.now()
        count = 0
        for job in queryset:
            job.status = Job.Status.EN_ROUTE
            if not job.en_route_at:
                job.en_route_at = now
            job.save(update_fields=["status", "en_route_at", "updated_at"])
            title, body = STATUS_MESSAGES[Job.Status.EN_ROUTE]
            send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})
            count += 1
        self.message_user(request, f"{count} job(s) marked as En Route.")

    @admin.action(description="Mark selected jobs as In Progress")
    def mark_in_progress(self, request, queryset):
        now = timezone.now()
        count = 0
        for job in queryset:
            job.status = Job.Status.IN_PROGRESS
            if not job.started_at:
                job.started_at = now
            job.save(update_fields=["status", "started_at", "updated_at"])
            title, body = STATUS_MESSAGES[Job.Status.IN_PROGRESS]
            send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})
            count += 1
        self.message_user(request, f"{count} job(s) marked as In Progress.")

    @admin.action(description="Mark selected jobs as Completed")
    def mark_completed(self, request, queryset):
        now = timezone.now()
        count = 0
        for job in queryset:
            job.status = Job.Status.COMPLETED
            if not job.completed_at:
                job.completed_at = now
            job.save(update_fields=["status", "completed_at", "updated_at"])
            title, body = STATUS_MESSAGES[Job.Status.COMPLETED]
            send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})
            count += 1
        self.message_user(request, f"{count} job(s) marked as Completed.")

    @admin.action(description="Mark selected jobs as Cancelled")
    def mark_cancelled(self, request, queryset):
        now = timezone.now()
        count = 0
        for job in queryset:
            job.status = Job.Status.CANCELLED
            if not job.cancelled_at:
                job.cancelled_at = now
            job.save(update_fields=["status", "cancelled_at", "updated_at"])
            title, body = STATUS_MESSAGES[Job.Status.CANCELLED]
            send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})
            count += 1
        self.message_user(request, f"{count} job(s) marked as Cancelled.")


@admin.register(JobOffer)
class JobOfferAdmin(admin.ModelAdmin):
    list_display = ("job", "mechanic", "ring", "status", "distance_km", "offered_at", "expires_at")
    list_filter = ("status", "ring")
    search_fields = ("job__id", "mechanic__user__username")


@admin.register(JobFinding)
class JobFindingAdmin(admin.ModelAdmin):
    list_display = ("job", "title", "severity", "estimated_cost", "customer_status", "created_at")
    list_filter = ("severity", "customer_status")
    search_fields = ("job__id", "title", "description")


@admin.register(JobReview)
class JobReviewAdmin(admin.ModelAdmin):
    list_display = ("job", "customer", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("job__id", "customer__username", "comment")

