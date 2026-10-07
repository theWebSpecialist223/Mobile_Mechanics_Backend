from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import PushToken
from .serializers import RegisterSerializer, UserSerializer, PushTokenSerializer

class RegisterUserView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

class UserInfoView(generics.RetrieveAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    
    def get_object(self):
        return self.request.user


class RegisterPushTokenView(generics.CreateAPIView):
    """POST -> registers (or re-links) an Expo push token for the current user.

    update_or_create in the serializer keyed on the token itself handles
    re-registration on every login automatically: reinstalls, token
    rotation, and a device changing owners all just work without needing
    explicit invalidation logic.
    """

    serializer_class = PushTokenSerializer
    permission_classes = [IsAuthenticated]


class UnregisterPushTokenView(APIView):
    """
    DELETE /accounts/push-tokens/<expo_token>/
    Removes the device push token on logout or account switch so the
    user no longer receives notifications on that device.
    """
    permission_classes = [IsAuthenticated]

    def delete(self, request, expo_token):
        deleted, _ = PushToken.objects.filter(
            user=request.user, expo_push_token=expo_token
        ).delete()
        if not deleted:
            return Response(
                {"detail": "Token not found or does not belong to you."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)