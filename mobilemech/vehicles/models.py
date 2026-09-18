from django.db import models
from accounts.models import User
import uuid

class Vehicle(models.Model):
    ### Vehicles get Registered by customers and are linked to their accounts
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='vehicles')
    color = models.CharField(max_length=50, null=True, blank=True)
    make = models.CharField(max_length=255)
    model = models.CharField(max_length=50)
    year = models.PositiveBigIntegerField()
    plate_number = models.CharField(max_length=20)
    vin = models.CharField(
        "VIN", 
        max_length=17, 
        blank=True, 
        help_text="Vehicle identification number, if known — optional at signup"
        )
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        #Note that vehicles can have same plates but with different Userss
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.year} {self.make} {self.model} {self.plate_number}"
    


