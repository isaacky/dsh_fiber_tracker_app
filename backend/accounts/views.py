from django.conf import settings as dj_settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db.models import Q
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import User
from .serializers import UserSerializer


class MeView(APIView):
    read_roles = "*"

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.select_related("subcontractor").order_by("username")
    serializer_class = UserSerializer
    read_roles = ("pm",)
    write_roles = ("pm",)
    filterset_fields = ("role", "subcontractor", "is_active")
    search_fields = ("username", "first_name", "last_name", "email")

    @action(detail=True, methods=["post"])
    def send_reset(self, request, pk=None):
        """PM: email the user a password-reset link."""
        user = self.get_object()
        if not user.email:
            return Response({"detail": "This user has no email address. Add one first."}, status=400)
        send_reset_email(user)
        return Response({"detail": f"Reset link sent to {user.email}."})


# ---------------------------------------------------------------- passwords


def _check_password(password, user=None):
    try:
        validate_password(password, user)
    except DjangoValidationError as e:
        raise serializers.ValidationError({"password": list(e.messages)})


def send_reset_email(user):
    """Email a one-time link (valid for PASSWORD_RESET_TIMEOUT, default 3 days; used once)."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{dj_settings.FRONTEND_URL.rstrip('/')}/reset-password?uid={uid}&token={token}"
    hours = dj_settings.PASSWORD_RESET_TIMEOUT // 3600
    send_mail(
        subject="Reset your Fibre Build Tracker password",
        message=(
            f"Hello {user.get_full_name() or user.username},\n\n"
            f"Someone asked to reset the password for your Fibre Build Tracker account ({user.username}).\n"
            f"To choose a new password, open this link (valid for {hours} hours, single use):\n\n{link}\n\n"
            "If you did not ask for this, you can ignore this email — your password stays the same.\n"
        ),
        from_email=None,
        recipient_list=[user.email],
    )


class ForgotPasswordView(APIView):
    """POST {"email": "..."} (or a username). Always answers the same way so it can't be used to probe accounts."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password"

    def post(self, request):
        ident = (request.data.get("email") or "").strip()
        if ident:
            for user in User.objects.filter(Q(email__iexact=ident) | Q(username__iexact=ident), is_active=True):
                if user.email:
                    send_reset_email(user)
        return Response({"detail": "If an account matches, a reset link has been sent to its email address."})


class ResetPasswordView(APIView):
    """POST {"uid", "token", "password"} from the emailed link."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password"

    def post(self, request):
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(request.data.get("uid", ""))), is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None
        if not user or not default_token_generator.check_token(user, request.data.get("token", "")):
            return Response({"detail": "This reset link is invalid or has expired. Ask for a new one."},
                            status=status.HTTP_400_BAD_REQUEST)
        password = request.data.get("password") or ""
        _check_password(password, user)
        user.set_password(password)
        user.save()
        return Response({"detail": "Password changed. You can now sign in."})


class ChangePasswordView(APIView):
    """POST {"old_password", "new_password"} for the signed-in user."""

    read_roles = "*"
    write_roles = "*"

    def post(self, request):
        user = request.user
        if not user.check_password(request.data.get("old_password") or ""):
            return Response({"old_password": ["Current password is wrong."]}, status=status.HTTP_400_BAD_REQUEST)
        new = request.data.get("new_password") or ""
        _check_password(new, user)
        user.set_password(new)
        user.save()
        return Response({"detail": "Password changed."})
