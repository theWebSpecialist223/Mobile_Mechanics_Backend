from django.urls import path
from . import views

urlpatterns = [
    path("apply/", views.SubmitApplicationView.as_view(), name='mechanic-apply'),
    path('apply/status/', views.MyApplicationStatusView.as_view(), name='mechanic-apply-status'),
    path('apply/resubmit/', views.ResubmitApplicationView.as_view(), name='mechanic-apply-resubmit'),
    path("applications/", views.ApplicationQueueView.as_view(), name='application-queue'),
    path("applications/<uuid:pk>/", views.ApplicationDetailView.as_view(), name='application-detail'),
    path("applications/<uuid:pk>/review/", views.ReviewApplicationView.as_view(), name='application-review'),
    # Staff-only: roster of all approved mechanics for the assignment picker
    path("roster/", views.MechanicRosterView.as_view(), name='mechanic-roster'),
    # Mechanic-facing endpoints
    path("me/", views.MechanicProfileView.as_view(), name='mechanic-me'),
    path("availability/", views.MechanicAvailabilityView.as_view(), name='mechanic-availability'),
]
