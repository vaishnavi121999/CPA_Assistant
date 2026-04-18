"""Auth + identity endpoints for M0. Minimal surface; full flows in M1+."""
from __future__ import annotations

from django.contrib.auth import authenticate, login, logout
from django_otp import devices_for_user
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from core.audit import record as audit


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request: Request) -> Response:
    u = request.user
    return Response(
        {
            "id": str(u.id),
            "email": u.email,
            "firm_id": str(u.firm_id) if u.firm_id else None,
            "mfa_verified": request.user.is_verified() if hasattr(request.user, "is_verified") else False,
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request: Request) -> Response:
    from core.models import User
    
    email = request.data.get("email", "")
    password = request.data.get("password", "")
    
    # Look up user by email with firm, then authenticate with username
    try:
        user_obj = User.objects.select_related("firm").get(email=email)
        user = authenticate(request, username=user_obj.username, password=password)
    except User.DoesNotExist:
        user = None
    
    if user is None:
        return Response({"detail": "invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)
    login(request, user)
    audit(
        firm=user.firm,
        actor=user,
        action="login",
        target_type="user",
        target_id=str(user.id),
        context={},
    )
    # Require TOTP if any confirmed device exists.
    has_totp = any(d for d in devices_for_user(user, confirmed=True))
    return Response({"mfa_required": has_totp})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def verify_totp(request: Request) -> Response:
    token = request.data.get("token", "")
    for device in devices_for_user(request.user, confirmed=True):
        if isinstance(device, TOTPDevice) and device.verify_token(token):
            request.user.otp_device = device
            audit(
                firm=request.user.firm,
                actor=request.user,
                action="mfa_challenge",
                target_type="user",
                target_id=str(request.user.id),
                context={"result": "ok"},
            )
            return Response({"verified": True})
    audit(
        firm=request.user.firm,
        actor=request.user,
        action="mfa_challenge",
        target_type="user",
        target_id=str(request.user.id),
        context={"result": "fail"},
    )
    return Response({"detail": "invalid token"}, status=status.HTTP_401_UNAUTHORIZED)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request: Request) -> Response:
    logout(request)
    return Response({"ok": True})
