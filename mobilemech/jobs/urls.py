from django.urls import path
from . import views

urlpatterns = [
    path("", views.JoblistCreateView.as_view(), name='jobs-list-create'),
    path("<uuid:pk>/", views.JobDetailView.as_view(), name='job-detail')
]
