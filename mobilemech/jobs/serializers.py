from rest_framework import serializers
from .models import Job

class JobSerializer(serializers.ModelSerializer):
    """
    One serializer for both creating a job request and reading one back —
    same pattern as vehicles.VehicleSerializer. `vehicle`/`issue_description`/
    `latitude`/`longitude` are writable (what the customer submits);
    everything else (mechanic, status, all timestamps) is system-managed.
    """
    
    class Meta:
        model = Job
        fields = [
            'id', 'customer', 'mechanic', 'vehicle', 'issue_description',
            'latitude', 'longitude', 'status', 'requested_at', 'updated_at',
            'accepted_at', 'en_route_at', 'started_at', 'completed_at', 'cancelled_at'
        ]
        read_only_fields = [
            "id", "customer", "mechanic", "status",
            "requested_at", "updated_at", "accepted_at", "en_route_at",
            "started_at", "completed_at", "cancelled_at",
        ]
        
    def validate_vehicle(self, value):
        #make sure a customer will only request service for their service
        request = self.context["request"]
        if value.owner != request.user:
            raise serializers.ValidationError(
                "You can only request service or Repair for your own vehicle"
            )
        return value
        
    def create(self, validated_data):
        #customer is never supplied by client only logged in User
        validated_data["customer"] = self.context["request"].user
        return super().create(validated_data)
            