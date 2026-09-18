from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from . serializers import VehicleSerializer
from .models import Vehicle

class VehicleListCreate(generics.ListCreateAPIView):
    serializer_class = VehicleSerializer
    permission_classes = [IsAuthenticated]
    
    #IT GETS VEHICLES REGISTERED TO THE LOGGED IN USER
    def get_queryset(self):
        return Vehicle.objects.filter(owner= self.request.user)

class VehicleDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = VehicleSerializer
    permission_classes = IsAuthenticated

    def get_queryset(self):
        return Vehicle.objects.filter(owner=self.request.user)
