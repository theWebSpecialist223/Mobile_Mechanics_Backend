from rest_framework import serializers
from .models import Job
from mechanics.models import Mechanic


class MechanicSummarySerializer(serializers.ModelSerializer):
    """
    Lightweight read-only snapshot of a mechanic for embedding in job responses
    and in the admin assignment roster.  We pull full_legal_name from the
    linked application so the customer sees a real name, not a username.
    """
    full_name = serializers.CharField(
        source="application.full_legal_name", read_only=True
    )
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Mechanic
        fields = [
            "id", "username", "full_name",
            "specializations", "rating", "is_available",
        ]


class JobSerializer(serializers.ModelSerializer):
    """
    One serializer for both creating a job request and reading one back.
    `vehicle`/`issue_description`/`latitude`/`longitude` are writable (what
    the customer submits); everything else is system-managed.

    On reads, `mechanic` is expanded to a nested MechanicSummarySerializer
    so the client can display the mechanic's name without a second request.
    """
    mechanic = MechanicSummarySerializer(read_only=True)

    class Meta:
        model = Job
        fields = [
            'id', 'customer', 'mechanic', 'vehicle', 'issue_description',
            'latitude', 'longitude',
            # Service booking fields
            'job_type', 'service_type', 'spares_handling',
            'status', 'requested_at', 'updated_at',
            'accepted_at', 'en_route_at', 'started_at', 'completed_at', 'cancelled_at'
        ]
        read_only_fields = [
            "id", "customer", "mechanic", "status",
            "requested_at", "updated_at", "accepted_at", "en_route_at",
            "started_at", "completed_at", "cancelled_at",
        ]

    def validate_vehicle(self, value):
        # make sure a customer will only request service for their own vehicle
        request = self.context["request"]
        if value.owner != request.user:
            raise serializers.ValidationError(
                "You can only request service or Repair for your own vehicle"
            )
        return value

    def create(self, validated_data):
        # customer is never supplied by client — always the logged-in user
        validated_data["customer"] = self.context["request"].user
        return super().create(validated_data)


class AssignJobSerializer(serializers.Serializer):
    """
    Staff-only. Accepts a mechanic UUID and assigns that mechanic to the job.
    This is intentionally NOT a ModelSerializer — the assignment logic lives
    in the view, not in save(), so we keep full control over what happens
    (status transition, timestamp, etc.).
    """
    mechanic = serializers.PrimaryKeyRelatedField(
        queryset=Mechanic.objects.all(),
        help_text="UUID of an approved Mechanic to assign to this job.",
    )


class AdvanceJobStatusSerializer(serializers.Serializer):
    """
    Staff-only. Validates the target status for the advance-status endpoint.
    The view still enforces that the transition is legal from the job's
    *current* status — this serializer only ensures the value is in the
    set of statuses an admin is ever allowed to set directly.
    """
    ALLOWED_STATUSES = [
        "en_route",
        "in_progress",
        "completed",
        "cancelled",
    ]

    status = serializers.ChoiceField(
        choices=ALLOWED_STATUSES,
        help_text="The target status to transition this job to.",
    )