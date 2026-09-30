from django.urls import path
from . import views

urlpatterns = [
    # Customer endpoints
    path("", views.JoblistCreateView.as_view(), name='jobs-list-create'),
    path("<uuid:pk>/", views.JobDetailView.as_view(), name='job-detail'),

    # Staff / Admin endpoints
    path("admin/queue/", views.AdminJobQueueView.as_view(), name='admin-job-queue'),
    path("admin/all/", views.AdminAllJobsView.as_view(), name='admin-all-jobs'),
    path("<uuid:pk>/assign/", views.AssignJobView.as_view(), name='job-assign'),
    path("<uuid:pk>/advance-status/", views.AdvanceJobStatusView.as_view(), name='job-advance-status'),
]
