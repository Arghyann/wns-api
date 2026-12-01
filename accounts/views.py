from django.contrib.auth import authenticate
from django.db import transaction
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Role, User
from .permissions import IsAdmin
from .serializers import (PasswordSerializer, UserCreateSerializer,
                          UserSerializer, UserUpdateSerializer)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        username = str(request.data.get("username", "")).strip()
        password = str(request.data.get("password", ""))
        user = authenticate(request, username=username, password=password)
        # Same response for unknown user, wrong password and deactivated account.
        if user is None or not user.is_active:
            return Response({"detail": "Invalid username or password."},
                            status=status.HTTP_401_UNAUTHORIZED)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": UserSerializer(user).data})


class LogoutView(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


def _other_active_admins(exclude_id):
    return User.objects.filter(role=Role.ADMIN, is_active=True).exclude(pk=exclude_id)


class UserListCreateView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(UserSerializer(User.objects.order_by("username"), many=True).data)

    def post(self, request):
        s = UserCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    permission_classes = [IsAdmin]

    def _get(self, pk):
        from django.shortcuts import get_object_or_404
        return get_object_or_404(User, pk=pk)

    def get(self, request, pk):
        return Response(UserSerializer(self._get(pk)).data)

    @transaction.atomic
    def patch(self, request, pk):
        user = User.objects.select_for_update().filter(pk=pk).first()
        if user is None:
            return Response({"detail": "Not found."}, status=404)
        s = UserUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        new_role = data.get("role", user.role)
        new_active = data.get("is_active", user.is_active)
        loses_admin = user.role == Role.ADMIN and user.is_active and (
            new_role != Role.ADMIN or not new_active)
        if loses_admin:
            if user.pk == request.user.pk:
                return Response({"detail": "You cannot demote or deactivate yourself."},
                                status=status.HTTP_409_CONFLICT)
            if not _other_active_admins(user.pk).exists():
                return Response({"detail": "Cannot remove the last active admin."},
                                status=status.HTTP_409_CONFLICT)
        user.role, user.is_active = new_role, new_active
        user.save()
        if not new_active:
            Token.objects.filter(user=user).delete()
        return Response(UserSerializer(user).data)

    @transaction.atomic
    def delete(self, request, pk):
        """Remove access: deactivate (keeps pallet/audit history intact)."""
        user = User.objects.select_for_update().filter(pk=pk).first()
        if user is None:
            return Response({"detail": "Not found."}, status=404)
        if user.pk == request.user.pk:
            return Response({"detail": "You cannot remove your own access."},
                            status=status.HTTP_409_CONFLICT)
        if user.role == Role.ADMIN and user.is_active and not _other_active_admins(user.pk).exists():
            return Response({"detail": "Cannot remove the last active admin."},
                            status=status.HTTP_409_CONFLICT)
        user.is_active = False
        user.save()
        Token.objects.filter(user=user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserPasswordView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk):
        from django.shortcuts import get_object_or_404
        user = get_object_or_404(User, pk=pk)
        s = PasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user.set_password(s.validated_data["password"])
        user.save()
        Token.objects.filter(user=user).delete()  # force re-login everywhere
        return Response(status=status.HTTP_204_NO_CONTENT)
