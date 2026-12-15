"""Serializers for registration, authentication and user profiles."""

from __future__ import annotations

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed

from apps.accounts.models import UserProfile

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """Public representation of an authenticated user."""

    role = serializers.SerializerMethodField()
    organization = serializers.SerializerMethodField()
    is_admin = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "organization",
            "is_admin",
            "is_staff",
            "date_joined",
        ]
        read_only_fields = fields

    def get_role(self, obj) -> str:
        profile = getattr(obj, "profile", None)
        return profile.role if profile else UserProfile.Role.MEMBER

    def get_organization(self, obj) -> str:
        profile = getattr(obj, "profile", None)
        return profile.organization if profile else ""

    def get_is_admin(self, obj) -> bool:
        from apps.accounts.permissions import is_admin_user

        return is_admin_user(obj)


class UserRegistrationSerializer(serializers.Serializer):
    """Validate and create a new ASDE member account."""

    username = serializers.CharField(
        max_length=150,
        validators=[UnicodeUsernameValidator()],
    )
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )
    password_confirm = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )
    first_name = serializers.CharField(max_length=150, required=False, default="")
    last_name = serializers.CharField(max_length=150, required=False, default="")

    def validate_username(self, value: str) -> str:
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with this username already exists.")
        return value

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate(self, attrs: dict) -> dict:
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})

        candidate = User(
            username=attrs["username"],
            email=attrs["email"],
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    @transaction.atomic
    def create(self, validated_data: dict) -> User:
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")
        user = User.objects.create_user(password=password, **validated_data)
        UserProfile.objects.get_or_create(user=user)
        return user


class LoginSerializer(serializers.Serializer):
    """Authenticate by username or email and password."""

    username = serializers.CharField(
        help_text="Username or email address.",
        trim_whitespace=True,
    )
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate(self, attrs: dict) -> dict:
        request = self.context.get("request")
        identifier = attrs["username"].strip()
        user = authenticate(request=request, username=identifier, password=attrs["password"])

        if user is None and "@" in identifier:
            candidate = User.objects.filter(email__iexact=identifier, is_active=True).first()
            if candidate is not None:
                user = authenticate(
                    request=request,
                    username=candidate.username,
                    password=attrs["password"],
                )

        if user is None:
            raise AuthenticationFailed("Invalid username/email or password.")
        if not user.is_active:
            raise AuthenticationFailed("This account is inactive.")

        attrs["user"] = user
        return attrs


class AuthResponseSerializer(serializers.Serializer):
    """Token and user returned by registration and login."""

    token = serializers.CharField(read_only=True)
    user = UserSerializer(read_only=True)


def issue_token(user) -> Token:
    """Return the user's API token, creating one on first login/registration."""
    token, _ = Token.objects.get_or_create(user=user)
    return token
