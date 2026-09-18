from django.urls import path
from . views import VehicleListCreate, VehicleDetailView

urlpatterns = [
    path('', VehicleListCreate.as_view(), name="vehicle-list-create"),
    path('<uuid:pk>', VehicleDetailView.as_view(), name="vehicle-detail")
]
