"""
Comprehensive Authentication & User Serializers
Includes Registration, Login, Profile, Password Change, Reset, and Role Assignment.
"""

from rest_framework import serializers
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from users.models import CustomUser, UserRoleAudit
from hospitals.models import BloodBank, Hospital
from common.models import UserRole
from common.permissions import is_system_admin


class UserSerializer(serializers.ModelSerializer):
    """
    Standard serialized representation of a user profile.
    """
    role_display = serializers.CharField(source="get_role_display", read_only=True)
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    hospital_name = serializers.CharField(source="hospital.name", read_only=True)

    class Meta:
        model = CustomUser
        fields = [
            "id", "username", "email", "first_name", "last_name",
            "role", "role_display", "blood_bank", "blood_bank_name",
            "hospital", "hospital_name", "phone_number", "is_verified",
            "is_active", "is_superuser", "date_joined"
        ]
        read_only_fields = [
            "id", "date_joined", "is_verified", "role",
            "blood_bank", "hospital", "is_active", "is_superuser"
        ]


class UserRegistrationSerializer(serializers.ModelSerializer):
    """
    Serializer for registering a new user.
    Enforces password rules and role assignment security.
    """
    email = serializers.EmailField(required=True, allow_blank=False)
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = CustomUser
        fields = [
            "id", "username", "email", "password", "password_confirm",
            "first_name", "last_name", "role", "phone_number",
            "blood_bank", "hospital"
        ]
        read_only_fields = ["id"]

    def validate_email(self, value):
        normalized = (value or "").strip().lower()
        if not normalized:
            raise serializers.ValidationError("A valid email address is required.")
        if CustomUser.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email address already exists.")
        return normalized

    def validate_username(self, value):
        normalized = (value or "").strip()
        if not normalized:
            raise serializers.ValidationError("Username cannot be blank.")
        if CustomUser.objects.filter(username__iexact=normalized).exists():
            raise serializers.ValidationError("This username is already taken.")
        return normalized

    def validate(self, attrs):
        password = attrs.get("password")
        password_confirm = attrs.get("password_confirm")
        if password_confirm is not None and password != password_confirm:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})

        request = self.context.get("request")
        is_admin_request = bool(request and is_system_admin(request.user))

        if not is_admin_request:
            # Public self-registration may ONLY create un-affiliated DONOR accounts
            if "role" in attrs and attrs["role"] != UserRole.DONOR:
                raise serializers.ValidationError({
                    "role": (
                        "Privileged and staff roles cannot be self-assigned. "
                        "Public self-registration creates Donor accounts only."
                    )
                })
            if attrs.get("blood_bank") is not None:
                raise serializers.ValidationError({
                    "blood_bank": "Blood bank affiliation cannot be self-assigned during public registration."
                })
            if attrs.get("hospital") is not None:
                raise serializers.ValidationError({
                    "hospital": "Hospital affiliation cannot be self-assigned during public registration."
                })
            attrs["role"] = UserRole.DONOR
            attrs["blood_bank"] = None
            attrs["hospital"] = None
        else:
            attrs.setdefault("role", UserRole.DONOR)

        candidate_user = CustomUser(
            username=attrs.get("username", ""),
            email=attrs.get("email", ""),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_password(password, user=candidate_user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})

        return attrs

    def create(self, validated_data):
        from users.services import UserService
        validated_data.pop("password_confirm", None)
        return UserService.register_user(**validated_data)


class LoginSerializer(serializers.Serializer):
    """
    Validates user credentials (username or email + password).
    """
    username = serializers.CharField(required=True)
    password = serializers.CharField(write_only=True, required=True)

    def validate(self, attrs):
        username_or_email = (attrs.get("username") or "").strip()
        password = attrs.get("password")

        candidate = None
        if "@" in username_or_email:
            candidate = CustomUser.objects.filter(email__iexact=username_or_email).first()
        else:
            candidate = CustomUser.objects.filter(username__iexact=username_or_email).first()

        if candidate is None:
            raise serializers.ValidationError("Invalid credentials. Please verify your username/email and password.")

        # Verify password first so inactive status is only disclosed to holders of the right password
        if not candidate.check_password(password):
            raise serializers.ValidationError("Invalid credentials. Please verify your username/email and password.")

        if not candidate.is_active:
            raise serializers.ValidationError("This account has been disabled. Please contact the administrator.")

        user = authenticate(username=candidate.username, password=password)
        if not user:
            raise serializers.ValidationError("Invalid credentials. Please verify your username/email and password.")

        attrs["user"] = user
        return attrs


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """
    Allows user to update editable personal details.
    """
    class Meta:
        model = CustomUser
        fields = ["first_name", "last_name", "phone_number", "email"]

    def validate_email(self, value):
        user = self.instance
        if CustomUser.objects.filter(email__iexact=value).exclude(id=user.id).exists():
            raise serializers.ValidationError("This email is already in use by another account.")
        return value.lower()


class PasswordChangeSerializer(serializers.Serializer):
    """
    Allows authenticated users to change their password with validation.
    """
    old_password = serializers.CharField(write_only=True, required=True)
    new_password = serializers.CharField(write_only=True, min_length=8, required=True)
    confirm_password = serializers.CharField(write_only=True, required=True)

    def validate_old_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("The old password entered is incorrect.")
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "New passwords do not match."})
        if attrs["old_password"] == attrs["new_password"]:
            raise serializers.ValidationError({"new_password": "New password cannot be the same as the old password."})
        user = self.context["request"].user
        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)})
        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    """
    Initiates password reset by email without revealing account existence.
    """
    email = serializers.EmailField(required=True)

    def validate_email(self, value):
        return value.lower()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """
    Completes password reset using cryptographic token.
    """
    uidb64 = serializers.CharField(required=True)
    token = serializers.CharField(required=True)
    new_password = serializers.CharField(write_only=True, min_length=8, required=True)
    confirm_password = serializers.CharField(write_only=True, required=True)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        try:
            validate_password(attrs["new_password"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)})
        return attrs


class RoleAssignmentSerializer(serializers.Serializer):
    """
    Validates role changes and privilege escalation restrictions.
    """
    role = serializers.ChoiceField(choices=UserRole.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_role(self, value):
        request = self.context.get("request")
        caller = request.user

        is_system_admin = (
            caller.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN] or caller.is_superuser
        )

        if not is_system_admin:
            # Bank Administrator can only assign BANK_STAFF
            if caller.role == UserRole.BANK_ADMIN:
                if value not in [UserRole.BANK_STAFF, UserRole.LAB_TECH]:
                    raise serializers.ValidationError(
                        "Blood Bank Administrators may only assign the 'Blood Bank Staff' role."
                    )
            else:
                raise serializers.ValidationError("You do not have permission to modify roles.")

        return value


class FacilityAssociationSerializer(serializers.Serializer):
    """
    Associates a user with a blood bank or hospital.
    """
    blood_bank_id = serializers.UUIDField(required=False, allow_null=True)
    hospital_id = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs):
        bb_id = attrs.get("blood_bank_id")
        hosp_id = attrs.get("hospital_id")

        if bb_id:
            try:
                attrs["blood_bank"] = BloodBank.objects.get(id=bb_id)
            except BloodBank.DoesNotExist:
                raise serializers.ValidationError({"blood_bank_id": "Specified blood bank does not exist."})
        else:
            attrs["blood_bank"] = None

        if hosp_id:
            try:
                attrs["hospital"] = Hospital.objects.get(id=hosp_id)
            except Hospital.DoesNotExist:
                raise serializers.ValidationError({"hospital_id": "Specified hospital does not exist."})
        else:
            attrs["hospital"] = None

        return attrs


class UserRoleAuditSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source="user.username", read_only=True)
    assigned_by_username = serializers.CharField(source="assigned_by.username", read_only=True)

    class Meta:
        model = UserRoleAudit
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
