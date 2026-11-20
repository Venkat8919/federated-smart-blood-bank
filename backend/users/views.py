"""
Views for User management and authentication profiles.
"""

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from users.models import CustomUser, UserRoleAudit
from users.serializers import UserSerializer, UserRegistrationSerializer, UserRoleAuditSerializer
from common.permissions import IsSuperAdmin


class UserViewSet(viewsets.ModelViewSet):
    """
    CRUD API for user management with role-based restrictions.
    """
    queryset = CustomUser.objects.all().select_related("blood_bank", "hospital")
    serializer_class = UserSerializer

    def get_permissions(self):
        if self.action in ["create"]:
            return [permissions.AllowAny()]
        elif self.action in ["list", "destroy"]:
            return [IsSuperAdmin()]
        return [permissions.IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == "create":
            return UserRegistrationSerializer
        return UserSerializer

    @action(detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def me(self, request):
        """Returns the profile of the currently authenticated user."""
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)


class UserRoleAuditViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = UserRoleAudit.objects.all().select_related("user", "assigned_by")
    serializer_class = UserRoleAuditSerializer
    permission_classes = [IsSuperAdmin]
