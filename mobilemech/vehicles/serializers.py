from rest_framework import serializers
from .models import Vehicle

class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        fields = (
            'id',
            'make',
            'model',
            'year',
            'color',
            'vin',
            'created_at'
        )
        read_only_fields = ['id', 'created_at']
    
    def create(self, validated_data):
        #owner is always taken from the logged in User Always!!!
        validated_data['owner'] = self.context['request'].user
        return super().create(validated_data)