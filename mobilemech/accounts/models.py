from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    class RoleChoices(models.TextChoices):
        CUSTOMER = 'Customer',
        MECHANIC = 'Mechanic',
        
    
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    role = models.CharField(max_length=20, choices=RoleChoices.choices, default=RoleChoices.CUSTOMER)
    created_at = models.DateTimeField(auto_now_add=True)
    
    REQUIRED_FIELDS = ['email', 'phone_number']
    
    def __str__(self):
        return f"{self.username} ({self.role})"
    
    @property
    def is_approved_mechanic(self):
        return hasattr(self, "mechanic_profile")
    
class PushToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='push_tokens')
    expo_push_token = models.CharField(max_length=255, unique=True)
    device_id = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.user_id}-> {self.expo_push_token[:12]}..."