from django.urls import path
from . import views

urlpatterns = [
    path('register/', views.RegisterUserView.as_view(), name='register'),
    path('me/', views.UserInfoView.as_view()),
    path("push-tokens/", views.RegisterPushTokenView.as_view(), name="register-push-token"),
    path("push-tokens/<str:expo_token>/", views.UnregisterPushTokenView.as_view(), name="unregister-push-token"),
]