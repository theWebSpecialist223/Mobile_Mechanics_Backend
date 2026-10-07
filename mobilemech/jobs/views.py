from decimal import Decimal
from django.utils import timezone
from django.shortcuts import get_object_or_404
from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db.models import Q

from .serializers import (
    JobSerializer,
    AssignJobSerializer,
    AdvanceJobStatusSerializer,
    MechanicJobUpdateSerializer,
    MechanicSubmitDiagnosisSerializer,
    AdminSendQuoteSerializer,
    CustomerPayJobSerializer,
    JobReviewSerializer,
    JobFindingSerializer,
    JobFindingDecisionSerializer,
)
from .permissions import IsJobParticipant
from .models import Job, JobFinding
from mechanics.models import Mechanic
from mechanics.permissions import IsStaffReviewer
from accounts.tasks import send_push_notification
from payments.models import Invoice


STATUS_MESSAGES = {
    "assigned": ("Mechanic assigned", "A mechanic has been assigned to your job."),
    "en_route": ("Mechanic en route", "Your mechanic is on the way."),
    "diagnosing": ("Mechanic arrived", "Your mechanic has arrived and is inspecting your vehicle."),
    "quoted": ("Quotation ready", "Your repair quotation is ready. Tap to review and approve."),
    "paid": ("Payment confirmed", "Payment received! Your official invoice is issued. Mechanic cleared to begin."),
    "in_progress": ("Job in progress", "Repair work has started on your vehicle."),
    "completed": ("Job completed", "Your job is complete! Tap to rate your mechanic."),
    "cancelled": ("Job cancelled", "Your job has been cancelled."),
}


class JoblistCreateView(generics.ListCreateAPIView):
    """
    GET  -> list only the logged-in customer's own jobs (newest first).
    POST -> request a new service job.

    NOTE: this only ever shows jobs where the user is the CUSTOMER. A
    mechanic's-eye view comes later once the mechanic-facing screens are built.
    """
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Job.objects.filter(
            customer=self.request.user
        ).order_by("-requested_at")


class MechanicAssignedJobsView(generics.ListAPIView):
    """GET -> active jobs assigned to the authenticated mechanic."""
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Job.objects.filter(
            mechanic__user=self.request.user,
            status__in=[
                Job.Status.ASSIGNED,
                Job.Status.EN_ROUTE,
                Job.Status.DIAGNOSING,
                Job.Status.QUOTED,
                Job.Status.PAID,
                Job.Status.IN_PROGRESS,
            ],
        ).select_related("customer", "mechanic", "vehicle").order_by("requested_at")


class MechanicCompletedJobsView(generics.ListAPIView):
    """GET -> completed jobs and client reviews for the authenticated mechanic."""
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Job.objects.filter(
            mechanic__user=self.request.user,
            status=Job.Status.COMPLETED,
        ).select_related(
            "customer", "mechanic", "vehicle", "review", "review__customer"
        ).order_by("-completed_at")


class JobDetailView(generics.RetrieveAPIView):
    """
    GET -> a single job's full detail for its customer or assigned mechanic.
    The queryset and object permission both enforce that participant boundary.
    """
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated, IsJobParticipant]

    def get_queryset(self):
        # Staff (admins) can retrieve any job — needed for assign/detail screens
        if self.request.user.is_staff:
            return Job.objects.all()
        return Job.objects.filter(
            Q(customer=self.request.user) | Q(mechanic__user=self.request.user)
        )


# ---------------------------------------------------------------------------
# Staff / Admin endpoints
# ---------------------------------------------------------------------------

class AdminJobQueueView(generics.ListAPIView):
    """
    GET -> staff-only. Lists all jobs that still need admin attention:
    requested, assigned, en_route, diagnosing, quoted, paid, and in_progress.
    """
    serializer_class = JobSerializer
    permission_classes = [IsStaffReviewer]

    def get_queryset(self):
        return Job.objects.filter(
            status__in=[
                Job.Status.REQUESTED,
                Job.Status.ASSIGNED,
                Job.Status.EN_ROUTE,
                Job.Status.DIAGNOSING,
                Job.Status.QUOTED,
                Job.Status.PAID,
                Job.Status.IN_PROGRESS,
            ]
        ).order_by("requested_at")


class AdminAllJobsView(generics.ListAPIView):
    """
    GET -> staff-only. Complete job history — useful for the admin to audit
    past jobs and assess mechanic performance over time.
    """
    serializer_class = JobSerializer
    permission_classes = [IsStaffReviewer]

    def get_queryset(self):
        return Job.objects.all().order_by("-requested_at")


class AssignJobView(APIView):
    """
    POST -> staff-only. Assigns a specific mechanic to a job and transitions
    the job status from 'requested' → 'assigned'.

    Body: { "mechanic": "<mechanic-uuid>" }

    Design note: we deliberately do NOT use UpdateAPIView here. A PATCH to
    /jobs/<uuid>/ with a mechanic field would mean the base JobSerializer
    must allow mechanic to be writable, which opens a privilege escalation
    risk. Keeping the assignment on its own endpoint with its own serializer
    and its own permission class makes the privilege boundary explicit.
    """
    permission_classes = [IsStaffReviewer]

    def post(self, request, pk):
        try:
            job = Job.objects.get(pk=pk)
        except Job.DoesNotExist:
            return Response({"detail": "Job not found."}, status=status.HTTP_404_NOT_FOUND)

        if job.status not in [Job.Status.REQUESTED, Job.Status.ASSIGNED]:
            return Response(
                {"detail": f"Cannot assign a mechanic to a job with status '{job.status}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AssignJobSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        mechanic = serializer.validated_data["mechanic"]

        # --- Availability and active-job guard ---
        if not mechanic.is_available:
            return Response(
                {"detail": "This mechanic is currently marked as unavailable."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if mechanic.current_job is not None and mechanic.current_job_id != job.pk:
            return Response(
                {"detail": "This mechanic already has an active job assigned."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        job.mechanic = mechanic
        job.status = Job.Status.ASSIGNED
        job.accepted_at = timezone.now()   # record when an assignment was made
        job.save(update_fields=["mechanic", "status", "accepted_at", "updated_at"])

        # Track current job on mechanic profile
        mechanic.current_job = job
        mechanic.save(update_fields=["current_job"])

        title, body = STATUS_MESSAGES["assigned"]
        send_push_notification.delay(str(job.customer_id), title, body, {"job_id":str(job.id)})

        return Response(JobSerializer(job, context={"request": request}).data)



class AdvanceJobStatusView(APIView):
    """
    POST -> staff-only. Advances a job's status through the operational
    lifecycle after a mechanic has been assigned.
 
    Body: { "status": "en_route" | "in_progress" | "completed" | "cancelled" }
 
    Only valid forward transitions are accepted — the serializer enforces
    the allowed (from_status, to_status) pairs so the admin cannot skip
    stages or reopen a finished job.
    """
    permission_classes = [IsStaffReviewer]
 
    # Maps each status to the single status that may follow it.
    # Cancellation is always permitted from any non-terminal state and is
    # handled separately below.
    VALID_TRANSITIONS = {
        Job.Status.ASSIGNED:     Job.Status.EN_ROUTE,
        Job.Status.EN_ROUTE:     Job.Status.IN_PROGRESS,
        Job.Status.IN_PROGRESS:  Job.Status.COMPLETED,
    }
 
    TERMINAL_STATUSES = {
        Job.Status.COMPLETED,
        Job.Status.CANCELLED,
        Job.Status.EXPIRED,
    }
 
    def post(self, request, pk):
        try:
            job = Job.objects.get(pk=pk)
        except Job.DoesNotExist:
            return Response({"detail": "Job not found."}, status=status.HTTP_404_NOT_FOUND)
 
        if job.status in self.TERMINAL_STATUSES:
            return Response(
                {"detail": f"Job is already in a terminal state ('{job.status}') and cannot be advanced."},
                status=status.HTTP_400_BAD_REQUEST,
            )
 
        serializer = AdvanceJobStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]
 
        # Cancellation is always allowed from any non-terminal state.
        if new_status == Job.Status.CANCELLED:
            job.status = Job.Status.CANCELLED
            job.cancelled_at = timezone.now()
            job.save(update_fields=["status", "cancelled_at", "updated_at"])
 
            title, body = STATUS_MESSAGES[Job.Status.CANCELLED]
            send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})
 
            return Response(JobSerializer(job, context={"request": request}).data)
 
        # All other transitions must follow the defined progression.
        VALID_TRANSITIONS = {
            Job.Status.ASSIGNED: Job.Status.EN_ROUTE,
            Job.Status.EN_ROUTE: Job.Status.DIAGNOSING,
            Job.Status.DIAGNOSING: Job.Status.QUOTED,
            Job.Status.QUOTED: Job.Status.PAID,
            Job.Status.PAID: Job.Status.IN_PROGRESS,
            Job.Status.IN_PROGRESS: Job.Status.COMPLETED,
        }
        allowed_next = VALID_TRANSITIONS.get(job.status)
        if new_status != allowed_next:
            return Response(
                {
                    "detail": (
                        f"Cannot transition from '{job.status}' to '{new_status}'. "
                        f"Expected next status: '{allowed_next}'."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Stamp the appropriate lifecycle timestamp.
        timestamp_field = {
            Job.Status.EN_ROUTE:    "en_route_at",
            Job.Status.DIAGNOSING:  "arrived_at",
            Job.Status.QUOTED:      "quoted_at",
            Job.Status.PAID:        "paid_at",
            Job.Status.IN_PROGRESS: "started_at",
            Job.Status.COMPLETED:   "completed_at",
        }.get(new_status)

        job.status = new_status
        update_fields = ["status", "updated_at"]
        if timestamp_field:
            setattr(job, timestamp_field, timezone.now())
            update_fields.append(timestamp_field)

        job.save(update_fields=update_fields)

        # Clear mechanic's current_job on terminal states
        if new_status in (Job.Status.COMPLETED, Job.Status.CANCELLED) and job.mechanic:
            job.mechanic.current_job = None
            job.mechanic.save(update_fields=["current_job"])

        if new_status in STATUS_MESSAGES:
            title, body = STATUS_MESSAGES[new_status]
            send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})

        return Response(JobSerializer(job, context={"request": request}).data)


class MechanicJobUpdateView(APIView):
    """Allow an assigned mechanic to advance their own job and report completion."""
    permission_classes = [IsAuthenticated]

    VALID_TRANSITIONS = {
        Job.Status.ASSIGNED: Job.Status.EN_ROUTE,
        Job.Status.EN_ROUTE: Job.Status.DIAGNOSING,
        Job.Status.DIAGNOSING: Job.Status.DIAGNOSING,
        Job.Status.PAID: Job.Status.IN_PROGRESS,
        Job.Status.IN_PROGRESS: Job.Status.COMPLETED,
    }

    def post(self, request, pk):
        job = get_object_or_404(Job, pk=pk, mechanic__user=request.user)
        serializer = MechanicJobUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]

        if self.VALID_TRANSITIONS.get(job.status) != new_status:
            return Response(
                {"detail": f"Cannot transition from '{job.status}' to '{new_status}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        timestamp_field = {
            Job.Status.EN_ROUTE: "en_route_at",
            Job.Status.DIAGNOSING: "arrived_at",
            Job.Status.IN_PROGRESS: "started_at",
            Job.Status.COMPLETED: "completed_at",
        }.get(new_status)
        now = timezone.now()
        job.status = new_status
        update_fields = ["status", "updated_at"]
        if timestamp_field:
            setattr(job, timestamp_field, now)
            update_fields.append(timestamp_field)

        if new_status == Job.Status.COMPLETED:
            job.mechanic_notes = serializer.validated_data["mechanic_notes"].strip()
            job.spares_bought = [
                {
                    **spare,
                    "unit_cost": str(spare["unit_cost"]),
                }
                for spare in serializer.validated_data.get("spares_bought", [])
            ]
            update_fields.extend(["mechanic_notes", "spares_bought"])

        job.save(update_fields=update_fields)

        # Clear mechanic's current_job when the job is completed
        if new_status == Job.Status.COMPLETED and job.mechanic:
            job.mechanic.current_job = None
            job.mechanic.save(update_fields=["current_job"])

        if new_status in STATUS_MESSAGES:
            title, body = STATUS_MESSAGES[new_status]
            send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})

        return Response(JobSerializer(job, context={"request": request}).data)


class MechanicSubmitDiagnosisView(APIView):
    """
    POST /jobs/<uuid:pk>/diagnose/
    Mechanic submits on-site diagnosis notes and list of required spare parts.
    Transitions status to 'diagnosing'.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        job = get_object_or_404(Job, pk=pk, mechanic__user=request.user)
        if job.status not in [Job.Status.EN_ROUTE, Job.Status.DIAGNOSING]:
            return Response(
                {"detail": f"Cannot submit diagnosis when job status is '{job.status}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = MechanicSubmitDiagnosisSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        now = timezone.now()
        job.status = Job.Status.DIAGNOSING
        if not job.arrived_at:
            job.arrived_at = now
        job.diagnosed_at = now
        job.diagnosis_notes = serializer.validated_data["diagnosis_notes"]
        job.spares_needed = serializer.validated_data.get("spares_needed", [])
        job.save(update_fields=[
            "status", "arrived_at", "diagnosed_at", "diagnosis_notes", "spares_needed", "updated_at"
        ])

        title, body = STATUS_MESSAGES["diagnosing"]
        send_push_notification.delay(str(job.customer_id), title, body, {"job_id": str(job.id)})

        return Response(JobSerializer(job, context={"request": request}).data)


class AdminSendQuoteView(APIView):
    """
    POST /jobs/<uuid:pk>/send-quote/
    Admin prices the job (callout fee, labor, parts) and sends the quotation to the customer.
    Transitions status to 'quoted'.
    """
    permission_classes = [IsStaffReviewer]

    def post(self, request, pk):
        job = get_object_or_404(Job, pk=pk)
        # Enforce diagnosis gate: the mechanic must have already submitted findings
        if job.status not in [Job.Status.DIAGNOSING, Job.Status.QUOTED]:
            return Response(
                {"detail": f"Cannot send quotation when job status is '{job.status}'. Mechanic must have submitted a diagnosis first."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AdminSendQuoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        callout_fee = Decimal(str(serializer.validated_data["callout_fee"]))
        labor_fee = Decimal(str(serializer.validated_data["labor_fee"]))
        spares_needed = serializer.validated_data.get("spares_needed", job.spares_needed)

        spares_total = Decimal("0.00")
        for spare in spares_needed:
            qty = Decimal(str(spare.get("quantity", 1)))
            unit_cost = Decimal(str(spare.get("unit_cost", 0)))
            spares_total += (qty * unit_cost)

        total_amount = callout_fee + labor_fee + spares_total

        now = timezone.now()
        job.status = Job.Status.QUOTED
        job.callout_fee = callout_fee
        job.labor_fee = labor_fee
        job.spares_needed = spares_needed
        job.spares_total = spares_total
        job.total_amount = total_amount
        job.quoted_at = now
        job.save(update_fields=[
            "status", "callout_fee", "labor_fee", "spares_needed",
            "spares_total", "total_amount", "quoted_at", "updated_at"
        ])

        title, _ = STATUS_MESSAGES["quoted"]
        send_push_notification.delay(
            str(job.customer_id),
            title,
            f"Your repair quotation of ${total_amount:.2f} is ready. Tap to review and approve.",
            {"job_id": str(job.id), "total_amount": str(total_amount)}
        )

        return Response(JobSerializer(job, context={"request": request}).data)


class CustomerPayJobView(APIView):
    """
    POST /jobs/<uuid:pk>/pay/
    Customer approves the quote and makes payment (EcoCash / Cash / Transfer).
    Transitions status to 'paid', generates sequential Invoice, and alerts mechanic to begin work!
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        with transaction.atomic():
            job = get_object_or_404(
                Job.objects.select_for_update(), pk=pk
            )

            if job.customer != request.user and not request.user.is_staff:
                return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

            if job.status != Job.Status.QUOTED:
                return Response(
                    {"detail": f"Cannot pay for a job with status '{job.status}'. Expected 'quoted'."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            serializer = CustomerPayJobSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)

            payment_method = serializer.validated_data["payment_method"]
            payment_reference = serializer.validated_data.get("payment_reference", "").strip()

            now = timezone.now()
            inv_number = Invoice.generate_invoice_number()

            # Create official Invoice
            Invoice.objects.update_or_create(
                job=job,
                defaults={
                    "invoice_number": inv_number,
                    "customer": job.customer,
                    "callout_fee": job.callout_fee,
                    "labor_fee": job.labor_fee,
                    "spares_fee": job.spares_total,
                    "total_amount": job.total_amount,
                    "payment_method": payment_method,
                    "payment_reference": payment_reference,
                    "is_paid": True,
                    "paid_at": now,
                }
            )

            job.status = Job.Status.PAID
            job.payment_method = payment_method
            job.payment_reference = payment_reference
            job.invoice_number = inv_number
            job.paid_at = now
            job.save(update_fields=[
                "status", "payment_method", "payment_reference", "invoice_number", "paid_at", "updated_at"
            ])

        # Push to customer
        send_push_notification.delay(
            str(job.customer_id),
            "Payment Confirmed ✅",
            f"Payment of ${job.total_amount:.2f} received. Invoice #{inv_number} issued.",
            {"job_id": str(job.id), "invoice_number": inv_number}
        )

        # Push to mechanic: Green light to start repair!
        if job.mechanic and job.mechanic.user_id:
            send_push_notification.delay(
                str(job.mechanic.user_id),
                "Cleared to Work! 🟢",
                f"Customer paid ${job.total_amount:.2f} for Job. You are cleared to begin work.",
                {"job_id": str(job.id)}
            )

        return Response(JobSerializer(job, context={"request": request}).data)


class JobInvoiceDetailView(APIView):
    """
    GET /jobs/<uuid:pk>/invoice/
    Returns full invoice details for a job.
    """
    permission_classes = [IsAuthenticated, IsJobParticipant]

    def get(self, request, pk):
        job = get_object_or_404(Job, pk=pk)
        # Enforce participant-level object permission (customer, mechanic, or staff)
        self.check_object_permissions(request, job)
        try:
            invoice = job.invoice
        except Invoice.DoesNotExist:
            return Response({"detail": "No invoice generated for this job yet."}, status=status.HTTP_404_NOT_FOUND)

        return Response({
            "id": str(invoice.id),
            "invoice_number": invoice.invoice_number,
            "job_id": str(job.id),
            "customer_username": job.customer.username,
            "vehicle": f"{job.vehicle.year} {job.vehicle.make} {job.vehicle.model}",
            "mechanic_name": job.mechanic.application.full_legal_name if job.mechanic and hasattr(job.mechanic, "application") else (job.mechanic.user.username if job.mechanic else "Unassigned"),
            "callout_fee": str(invoice.callout_fee),
            "labor_fee": str(invoice.labor_fee),
            "spares_fee": str(invoice.spares_fee),
            "spares_items": job.spares_needed,
            "total_amount": str(invoice.total_amount),
            "payment_method": invoice.payment_method,
            "payment_reference": invoice.payment_reference,
            "is_paid": invoice.is_paid,
            "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
            "created_at": invoice.created_at.isoformat(),
        })


# ---------------------------------------------------------------------------
# Reviews & Inspection Findings endpoints
# ---------------------------------------------------------------------------

class CreateJobReviewView(generics.CreateAPIView):
    """
    POST /jobs/<uuid:pk>/review/
    Allows the customer to submit a 1-5 star review and comment after job completion.
    """
    serializer_class = JobReviewSerializer
    permission_classes = [IsAuthenticated]

    def get_serializer_context(self):
        context = super().get_serializer_context()
        job = generics.get_object_or_404(Job, pk=self.kwargs["pk"])
        context["job"] = job
        return context

    def perform_create(self, serializer):
        review = serializer.save()
        # Notify the mechanic of their new rating / feedback
        if review.job.mechanic and review.job.mechanic.user_id:
            send_push_notification.delay(
                str(review.job.mechanic.user_id),
                "New Customer Review ⭐",
                f"{review.customer.username} gave you a {review.rating}-star review.",
                {"job_id": str(review.job_id), "rating": review.rating},
            )


class JobFindingListCreateView(generics.ListCreateAPIView):
    """
    GET  /jobs/<uuid:pk>/findings/ -> List all findings logged for this job.
    POST /jobs/<uuid:pk>/findings/ -> Mechanic (or staff) logs a new finding discovered during service.
    """
    serializer_class = JobFindingSerializer
    permission_classes = [IsAuthenticated]

    def get_job(self):
        return generics.get_object_or_404(Job, pk=self.kwargs["pk"])

    def get_queryset(self):
        job = self.get_job()
        # Enforce participant or staff permission
        user = self.request.user
        if not (user.is_staff or job.customer == user or (job.mechanic and job.mechanic.user == user)):
            return JobFinding.objects.none()
        return JobFinding.objects.filter(job=job).order_by("-created_at")

    def perform_create(self, serializer):
        job = self.get_job()
        user = self.request.user

        # Ensure caller is the assigned mechanic or staff
        mechanic = getattr(user, "mechanic_profile", None)
        if not user.is_staff and (not job.mechanic or job.mechanic.user != user):
            raise serializers.ValidationError(
                "Only the mechanic assigned to this job or an administrator can log inspection findings."
            )

        reporting_mechanic = job.mechanic or mechanic
        finding = serializer.save(job=job, reported_by=reporting_mechanic)

        # Notify the customer in real-time via Celery + Expo
        send_push_notification.delay(
            str(job.customer_id),
            f"Inspection Alert: {finding.title}",
            f"Mechanic flagged a {finding.get_severity_display()} issue on your vehicle. Tap to review.",
            {"job_id": str(job.id), "finding_id": str(finding.id)},
        )


class JobFindingDecisionView(APIView):
    """
    POST /jobs/<uuid:job_pk>/findings/<uuid:finding_pk>/decide/
    Customer approves or declines extra work recommended by the mechanic.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, job_pk, finding_pk):
        job = generics.get_object_or_404(Job, pk=job_pk)
        finding = generics.get_object_or_404(JobFinding, pk=finding_pk, job=job)

        # Only the customer who owns the job can make this decision
        if job.customer != request.user:
            return Response(
                {"detail": "Only the customer who requested this job can approve or decline findings."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Prevent re-deciding an already resolved finding
        if finding.customer_status != JobFinding.CustomerStatus.PENDING:
            return Response(
                {"detail": f"This finding has already been {finding.customer_status}. Decisions cannot be changed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = JobFindingDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]

        finding.customer_status = decision
        finding.save(update_fields=["customer_status", "updated_at"])

        # Notify assigned mechanic of customer's response
        if job.mechanic and job.mechanic.user_id:
            send_push_notification.delay(
                str(job.mechanic.user_id),
                f"Finding {decision.capitalize()}",
                f"{request.user.username} {decision} additional work: {finding.title}",
                {"job_id": str(job.id), "finding_id": str(finding.id)},
            )

        return Response(JobFindingSerializer(finding, context={"request": request}).data)