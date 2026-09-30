from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db.models import Q

from .serializers import JobSerializer, AssignJobSerializer, AdvanceJobStatusSerializer
from .permissions import IsJobParticipant
from .models import Job
from mechanics.permissions import IsStaffReviewer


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
    requested, assigned, en_route, and in_progress. Completed/cancelled/expired
    jobs fall off this list — use AdminAllJobsView for history.
    Ordered oldest-first so nothing gets forgotten.
    """
    serializer_class = JobSerializer
    permission_classes = [IsStaffReviewer]

    def get_queryset(self):
        return Job.objects.filter(
            status__in=[
                Job.Status.REQUESTED,
                Job.Status.ASSIGNED,
                Job.Status.EN_ROUTE,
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
        job.mechanic = mechanic
        job.status = Job.Status.ASSIGNED
        job.accepted_at = timezone.now()   # record when an assignment was made
        job.save(update_fields=["mechanic", "status", "accepted_at", "updated_at"])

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
            return Response(JobSerializer(job, context={"request": request}).data)

        # All other transitions must follow the defined progression.
        allowed_next = self.VALID_TRANSITIONS.get(job.status)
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
            Job.Status.IN_PROGRESS: "started_at",
            Job.Status.COMPLETED:   "completed_at",
        }.get(new_status)

        job.status = new_status
        update_fields = ["status", "updated_at"]
        if timestamp_field:
            setattr(job, timestamp_field, timezone.now())
            update_fields.append(timestamp_field)

        job.save(update_fields=update_fields)
        return Response(JobSerializer(job, context={"request": request}).data)