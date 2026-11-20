"""
Serializers for User authentication and profiles.
"""

from rest_framework import serializers
from users.models import CustomUser, UserRoleAudit


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source="get_role_display", read_only=True)
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    hospital_name = serializers.CharField(source="hospital.name", read_only=True)

    class Meta:
        model = CustomUser
        fields = [
            "id", "username", "email", "first_name", "last_name",
            "role", "role_display", "blood_bank", "blood_bank_name",
            "hospital", "hospital_name", "phone_number", "is_verified",
            "is_active", "date_joined"
        ]
        read_only_fields = ["id", "date_joined", "is_verified"]


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = CustomUser
        fields = [
            "username", "email", "password", "first_name",
            "last_name", "role", "phone_number", "blood_bank", "hospital"
        ]

    def create(self, validated_data):
        from users.services import UserService
        return UserService.register_user(**validated_data)


class UserRoleAuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserRoleAudit
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
