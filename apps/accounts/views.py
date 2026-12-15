"""Authentication and profile API views."""

from __future__ import annotations

from django.contrib.auth import logout
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import (
    AuthResponseSerializer,
    LoginSerializer,
    UserRegistrationSerializer,
    UserSerializer,
    issue_token,
)


class RegisterView(APIView):
    """Create a member account and return an API token."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["accounts"],
        summary="Register a new user",
        request=UserRegistrationSerializer,
        responses={
            201: AuthResponseSerializer,
            400: OpenApiResponse(description="Invalid registration data."),
        },
    )
    def post(self, request: Request) -> Response:
        serializer = UserRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token = issue_token(user)
        return Response(
            {"token": token.key, "user": UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticate a user and return an API token."""

    # TokenAuthentication supplies a WWW-Authenticate header so failed logins
    # retain the semantically correct 401 status (DRF otherwise emits 403 when
    # no authenticator can provide a challenge).
    authentication_classes = [TokenAuthentication]
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["accounts"],
        summary="Log in with username/email and password",
        request=LoginSerializer,
        responses={
            200: AuthResponseSerializer,
            401: OpenApiResponse(description="Invalid credentials."),
        },
    )
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        token = issue_token(user)
        return Response({"token": token.key, "user": UserSerializer(user).data})


class MeView(APIView):
    """Return the authenticated user's profile."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["accounts"],
        summary="Retrieve the authenticated user's profile",
        responses={200: UserSerializer, 401: OpenApiResponse(description="Authentication required.")},
    )
    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)


class LogoutView(APIView):
    """Invalidate the current API token and/or session."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["accounts"],
        summary="Log out",
        request=None,
        responses={204: OpenApiResponse(description="Logged out.")},
    )
    def post(self, request: Request) -> Response:
        auth = request.auth
        if isinstance(auth, Token):
            auth.delete()
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)
