from django.urls import path
from .views import VehicleListCreate, VehicleDetailView, MileageLogView

urlpatterns = [
    path('', VehicleListCreate.as_view(), name="vehicle-list-create"),
    path('<uuid:pk>/', VehicleDetailView.as_view(), name="vehicle-detail"),
    path('<uuid:pk>/mileage/', MileageLogView.as_view(), name="vehicle-mileage-log"),
]
