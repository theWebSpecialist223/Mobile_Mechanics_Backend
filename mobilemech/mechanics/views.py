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
    MechanicRosterSerializer,
)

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
    
    def post(self, request, pk):
        application = get_object_or_404(MechanicApplication, pk=pk)
        serializer = MechanicApplicationReviewSerializer(
            application, data = request.data, context = {"request": request}
        )
        
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(MechanicApplicationSerializer(application).data)


class MechanicRosterView(generics.ListAPIView):
    """
    GET -> staff-only. Full list of all approved Mechanic profiles for the
    admin assignment picker.  Ordered by rating descending so the best
    mechanics naturally surface first, making the admin's choice easier.
    """
    serializer_class = MechanicRosterSerializer
    permission_classes = [IsStaffReviewer]

    def get_queryset(self):
        return Mechanic.objects.select_related(
            "user", "application"
        ).order_by("-rating")
