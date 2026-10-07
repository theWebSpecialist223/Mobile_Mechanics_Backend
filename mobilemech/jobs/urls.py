from django.urls import path
from . import views

urlpatterns = [
    # Customer endpoints
    path("", views.JoblistCreateView.as_view(), name='jobs-list-create'),
    path("my-assigned/", views.MechanicAssignedJobsView.as_view(), name='mechanic-assigned-jobs'),
    path("my-completed/", views.MechanicCompletedJobsView.as_view(), name='mechanic-completed-jobs'),
    path("<uuid:pk>/", views.JobDetailView.as_view(), name='job-detail'),

    # Staff / Admin endpoints
    path("admin/queue/", views.AdminJobQueueView.as_view(), name='admin-job-queue'),
    path("admin/all/", views.AdminAllJobsView.as_view(), name='admin-all-jobs'),
    path("<uuid:pk>/assign/", views.AssignJobView.as_view(), name='job-assign'),
    path("<uuid:pk>/advance-status/", views.AdvanceJobStatusView.as_view(), name='job-advance-status'),
    path("<uuid:pk>/mechanic-update/", views.MechanicJobUpdateView.as_view(), name='mechanic-job-update'),

    # Diagnosis, Quotation, Payment & Invoicing
    path("<uuid:pk>/diagnose/", views.MechanicSubmitDiagnosisView.as_view(), name='job-diagnose'),
    path("<uuid:pk>/send-quote/", views.AdminSendQuoteView.as_view(), name='job-send-quote'),
    path("<uuid:pk>/pay/", views.CustomerPayJobView.as_view(), name='job-pay'),
    path("<uuid:pk>/invoice/", views.JobInvoiceDetailView.as_view(), name='job-invoice'),

    # Reviews & Inspection Findings
    path("<uuid:pk>/review/", views.CreateJobReviewView.as_view(), name='job-review'),
    path("<uuid:pk>/findings/", views.JobFindingListCreateView.as_view(), name='job-findings'),
    path("<uuid:job_pk>/findings/<uuid:finding_pk>/decide/", views.JobFindingDecisionView.as_view(), name='job-finding-decide'),
]
