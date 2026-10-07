from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import MechanicApplication, Mechanic
from .permissions import IsStaffReviewer
from .serializers import (
    MechanicApplicationSerializer,
    MechanicApplicationReviewSerializer,
    MechanicResubmitSerializer,
    MechanicAvailabilitySerializer,
    MechanicRosterSerializer,
)
from accounts.tasks import send_push_notification

class SubmitApplicationView(generics.CreateAPIView):
    """
    Endpoint for applicants to submit their mechanic application.
    """
    serializer_class = MechanicApplicationSerializer
    permission_classes = [IsAuthenticated]
    
    def create(self, request, *args, **kwargs):
        # applicant is OneToOneField on the model, so this is the app-level
        # check that gives a clear error instead of a raw IntegrityError.
        if hasattr(request.user, 'mechanic_application'):
            return Response(
                {"detail":"You have already submitted an application."},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().create(request, *args, **kwargs)


class ResubmitApplicationView(generics.UpdateAPIView):
    """
    PATCH /mechanics/apply/resubmit/
    Lets an applicant update their application when it is in NEEDS_INFO status,
    then automatically resets it to SUBMITTED so staff see it again.
    """
    serializer_class = MechanicResubmitSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["patch"]

    def get_object(self):
        application = get_object_or_404(MechanicApplication, applicant=self.request.user)
        if application.status != MechanicApplication.Status.NEEDS_INFO:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied(
                "Resubmission is only allowed when your application status is 'needs_info'."
            )
        return application

class MyApplicationStatusView(generics.RetrieveAPIView):
    """GET -> lets the applicant check where their own application stands."""
    
    serializer_class = MechanicApplicationSerializer
    permission_classes = [IsAuthenticated]
    
    def get_object(self):
        return get_object_or_404(MechanicApplication, applicant=self.request.user)

class ApplicationQueueView(generics.ListAPIView):
    """
    GET -> staff-only review queue. Only applications still awaiting a
    decision — approved/rejected ones don't belong in an active queue.
    Ordering is inherited from MechanicApplication.Meta.ordering (oldest first).
    """
    
    serializer_class = MechanicApplicationSerializer
    permission_classes = [IsStaffReviewer]
    queryset = MechanicApplication.objects.filter(
        status__in=[
            MechanicApplication.Status.SUBMITTED, 
            MechanicApplication.Status.UNDER_REVIEW
            ]
        )


class ApplicationDetailView(generics.RetrieveAPIView):
    """GET -> staff-only: view all details of a specific application."""
    serializer_class = MechanicApplicationSerializer
    permission_classes = [IsStaffReviewer]
    queryset = MechanicApplication.objects.all()

    
class ReviewApplicationView(generics.UpdateAPIView):
    """POST -> staff decision endpoint: approve / reject / needs_info."""
    permission_classes = [IsStaffReviewer]
    
    # Push notification messages for each decision outcome
    DECISION_PUSH = {
        MechanicApplication.Status.APPROVED: (
            "Application Approved! 🎉",
            "Congratulations! Your mechanic application has been approved. Open the app to get started.",
        ),
        MechanicApplication.Status.REJECTED: (
            "Application Update",
            "Your mechanic application was not approved. Open the app to view the reviewer's feedback.",
        ),
        MechanicApplication.Status.NEEDS_INFO: (
            "Action Required ⚠️",
            "A reviewer has left notes on your application. Open the app to review and resubmit.",
        ),
    }

    def post(self, request, pk):
        application = get_object_or_404(MechanicApplication, pk=pk)
        serializer = MechanicApplicationReviewSerializer(
            application, data = request.data, context = {"request": request}
        )
        
        serializer.is_valid(raise_exception=True)
        serializer.save()

        # Notify the applicant so they don't need to reopen the app to see the decision.
        application.refresh_from_db()
        push_title, push_body = self.DECISION_PUSH.get(
            application.status, ("Application Update", "Your application status has changed.")
        )
        send_push_notification.delay(
            str(application.applicant_id),
            push_title,
            push_body,
            {"type": "application_review", "status": application.status},
        )

        return Response(MechanicApplicationSerializer(application).data)


class MechanicRosterView(generics.ListAPIView):
    """
    GET -> staff-only. Full list of all approved Mechanic profiles for the
    admin assignment picker. Ordered by rating descending so the best
    mechanics naturally surface first, making the admin's choice easier.

    Query params:
      ?available_only=1  (default) — only mechanics marked as available
      ?available_only=0            — all approved mechanics regardless of status
    """
    serializer_class = MechanicRosterSerializer
    permission_classes = [IsStaffReviewer]

    def get_queryset(self):
        qs = Mechanic.objects.select_related("user", "application").order_by("-rating")
        available_only = self.request.query_params.get("available_only", "1")
        if available_only != "0":
            qs = qs.filter(is_available=True)
        return qs


class MechanicAvailabilityView(generics.UpdateAPIView):
    """
    PATCH /mechanics/availability/
    Lets an approved mechanic toggle their own availability on or off.
    The mechanic dashboard "Ready for jobs" switch calls this endpoint.
    """
    serializer_class = MechanicAvailabilitySerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["patch"]

    def get_object(self):
        return get_object_or_404(Mechanic, user=self.request.user)


class MechanicProfileView(APIView):
    """
    GET /mechanics/me/
    Returns the authenticated mechanic's own profile fields needed by the
    dashboard: is_available, rating, current_job.  Read-only \u2014 mutations go
    through dedicated endpoints (availability/, etc).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        mechanic = get_object_or_404(Mechanic, user=request.user)
        return Response({
            "id": str(mechanic.pk),
            "is_available": mechanic.is_available,
            "rating": str(mechanic.rating),
            "current_job": str(mechanic.current_job_id) if mechanic.current_job_id else None,
            "specializations": mechanic.specializations,
        })
