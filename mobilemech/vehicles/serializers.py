from rest_framework import serializers
from datetime import date
from .models import Vehicle, MileageLog


class VehicleSerializer(serializers.ModelSerializer):
    """
    Used for both listing and creating vehicles.
    `owner`, `id`, `created_at`, and computed service fields are read-only.
    """
    # Computed service status fields — read-only, derived from model methods
    next_service_due = serializers.SerializerMethodField()
    service_status = serializers.SerializerMethodField()
    days_until_service = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = (
            'id',
            'make',
            'model',
            'year',
            'color',
            'vin',
            'plate_number',
            # Service history
            'last_service_date',
            'last_service_type',
            'last_service_mileage',
            # Current mileage
            'current_mileage',
            'mileage_updated_at',
            # Computed
            'next_service_due',
            'service_status',
            'days_until_service',
            'created_at',
        )
        read_only_fields = [
            'id', 'created_at', 'mileage_updated_at',
            'next_service_due', 'service_status', 'days_until_service',
        ]

    def get_next_service_due(self, obj):
        due = obj.next_service_due_date()
        return due.isoformat() if due else None

    def get_service_status(self, obj):
        return obj.service_status()

    def get_days_until_service(self, obj):
        due = obj.next_service_due_date()
        if due is None:
            return None
        return (due - date.today()).days

    def create(self, validated_data):
        # owner is always taken from the logged-in user — never from client input
        validated_data['owner'] = self.context['request'].user
        return super().create(validated_data)


class MileageLogSerializer(serializers.ModelSerializer):
    """
    Used by the monthly mileage update popup.
    The vehicle is taken from the URL, not client input.
    """
    class Meta:
        model = MileageLog
        fields = ('id', 'mileage', 'logged_at')
        read_only_fields = ('id', 'logged_at')