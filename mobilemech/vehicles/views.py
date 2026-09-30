from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.utils import timezone
from .serializers import VehicleSerializer, MileageLogSerializer
from .models import Vehicle, MileageLog


class VehicleListCreate(generics.ListCreateAPIView):
    serializer_class = VehicleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Security: always scope to the logged-in user's vehicles only
        return Vehicle.objects.filter(owner=self.request.user)


class VehicleDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = VehicleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Vehicle.objects.filter(owner=self.request.user)


class MileageLogView(APIView):
    """
    POST /vehicles/<uuid>/mileage/
    
    Accepts { "mileage": 45000 } from the customer's monthly popup.
    Records the entry in MileageLog and also updates the Vehicle's
    current_mileage snapshot so we have a fast denormalized read.
    
    We allow any number of updates — we don't enforce the "once a month"
    rule on the server. The frontend controls the popup frequency.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        # Security: only the vehicle owner can log mileage
        try:
            vehicle = Vehicle.objects.get(pk=pk, owner=request.user)
        except Vehicle.DoesNotExist:
            return Response(
                {"detail": "Vehicle not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = MileageLogSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Save the log entry
        log = serializer.save(vehicle=vehicle)

        # Update the vehicle's denormalized snapshot
        vehicle.current_mileage = log.mileage
        vehicle.mileage_updated_at = timezone.now()
        vehicle.save(update_fields=["current_mileage", "mileage_updated_at"])

        return Response(MileageLogSerializer(log).data, status=status.HTTP_201_CREATED)
