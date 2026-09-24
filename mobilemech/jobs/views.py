from rest_framework.permissions import IsAuthenticated
from rest_framework import generics
from django.db.models import Q
from .serializers import JobSerializer
from .permissions import IsJobParticipant
from .models import Job
  
class JoblistCreateView(generics.ListCreateAPIView):
    """
        GET  -> list only the logged-in user's own requested jobs (as customer).
        POST -> request a new service job.
    
        NOTE: this only ever shows jobs where the user is the CUSTOMER. A
        mechanic's-eye view ("jobs assigned to me") doesn't exist yet — that
        comes with the offer/accept flow, since a job only has a mechanic
        once an offer's been accepted.
    """
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return Job.objects.filter(
            customer = self.request.user
        ).order_by("-requested_at")
    
class JobDetailView(generics.RetrieveAPIView):
    """
    GET -> a single job's full detail for its customer or assigned mechanic.
    The queryset and object permission both enforce that participant boundary.
    """
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated, IsJobParticipant]

    def get_queryset(self):
        return Job.objects.filter(
            Q(customer=self.request.user) | Q(mechanic__user=self.request.user)
        )