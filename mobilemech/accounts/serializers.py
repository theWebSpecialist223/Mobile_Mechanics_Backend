from django.contrib.auth import get_user_model
from rest_framework import serializers  
from django.contrib.auth.password_validation import validate_password

User = get_user_model()

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    
    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'email',
            'phone_number',
            'password',
            'role'
        )
    def validate_role(self, value):
        '''Signup Only declares Intent'''
        #becoming an operational Mechanic requires further processing
        if value not in (User.RoleChoices.CUSTOMER, User.RoleChoices.MECHANIC):
            raise serializers.ValidationError("Invalid Role")
        return value
    
    def create(self,validated_data):
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user
    
class UserSerializer(serializers.ModelSerializer):
    is_approved_mechanic = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'phone_number',
            'role',
            'is_approved_mechanic',
            'is_staff',            # needed by the app to route to AdminNavigator
        )
        
        read_only_fields = fields