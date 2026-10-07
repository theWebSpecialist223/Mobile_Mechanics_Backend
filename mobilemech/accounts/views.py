from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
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