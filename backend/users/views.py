"""Vistas de autenticación, cuentas y directorios de usuarios para /api/v1/."""


from axes.utils import reset as reset_login_attempts
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils.translation import gettext as _
from rest_framework import generics, status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from audit.mixins import AuditLogMixin
from common.exceptions import UNAUTHORIZED_BODY
from common.permissions import IsBossOrSuperAdmin, IsSuperAdmin
from common.security import log_unauthorized, looks_malicious
from common.uploads import UploadRejected, validate_upload

from .areas import is_removed_area
from .devices import DEVICE_CLAIM, find_device, register_device, set_device_cookie
from .models import User
from .serializers import (
    AuthenticatedUserSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .sessions import revoke_all_sessions
from .staff_import import StaffFileError, import_staff

# La cookie de refresh solo viaja a /api/v1/auth/*, reduciendo su exposicion al resto de la API.
REFRESH_COOKIE_PATH = "/api/v1/auth/"


def _set_auth_cookies(response, refresh: RefreshToken):
    """Escribe access y refresh como cookies httpOnly; el JS del frontend nunca ve los tokens."""
    common = {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,
        "samesite": settings.AUTH_COOKIE_SAMESITE,
    }
    response.set_cookie(
        settings.AUTH_COOKIE_ACCESS_NAME,
        str(refresh.access_token),
        max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
        **common,
    )
    response.set_cookie(
        settings.AUTH_COOKIE_REFRESH_NAME,
        str(refresh),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=REFRESH_COOKIE_PATH,
        **common,
    )


def _unauthorized(code):
    """Respuesta única de seguridad (common/exceptions.py): el motivo real solo queda en el log y la auditoría."""
    return Response(dict(UNAUTHORIZED_BODY), status=code)


def _clear_auth_cookies(response):
    """Borra las cookies de sesion; el path debe coincidir con el usado al crearlas o el navegador no las elimina."""
    response.delete_cookie(settings.AUTH_COOKIE_ACCESS_NAME)
    response.delete_cookie(settings.AUTH_COOKIE_REFRESH_NAME, path=REFRESH_COOKIE_PATH)


class LoginView(AuditLogMixin, APIView):
    """POST /auth/login/: autentica con username y contraseña y emite cookies JWT httpOnly.

    Es pública, limitada por tasa y protegida contra intentos repetidos por django-axes.
    No incluye los tokens en el cuerpo de respuesta; registra el resultado sin registrar credenciales.
    """
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            log_unauthorized(request, "invalid_login_payload")
            return _unauthorized(status.HTTP_400_BAD_REQUEST)
        credentials = serializer.validated_data
        username = credentials["username"]
        password = credentials["password"]

        # El navegador declara si esta en modo privado/incognito. Es defensa en
        # profundidad: el bloqueo principal ocurre en el frontend.
        if request.data.get("private_mode") is True:
            log_unauthorized(request, "private_mode")
            return _unauthorized(status.HTTP_403_FORBIDDEN)
        if looks_malicious(username):
            log_unauthorized(request, "malicious_username")
            return _unauthorized(status.HTTP_403_FORBIDDEN)

        # Axes locks a username/IP pair after repeated failures. Check a valid
        # password against Django's normal backend first so a stale lockout
        # cannot reject the account owner; invalid credentials still pass
        # through Axes below and continue to count toward brute-force limits.
        # Un usuario inexistente no necesita la primera verificacion (evita un hash de clave extra).
        registered = User.objects.filter(username=username).exists()
        user = None
        if registered:
            candidate = ModelBackend().authenticate(request=request, username=username, password=password)
            if candidate is not None and candidate.is_active:
                reset_login_attempts(username=candidate.username)
                user = candidate
        try:
            if user is None:
                user = authenticate(request=request, username=username, password=password)
        except PermissionDenied:  # django-axes: account temporarily locked
            log_unauthorized(request, "locked_out")
            return _unauthorized(status.HTTP_403_FORBIDDEN)
        if user is None or not user.is_active:
            log_unauthorized(request, "wrong_password" if registered else "unknown_user")
            # Misma respuesta exista o no la cuenta: no se revela qué documentos están registrados.
            return _unauthorized(status.HTTP_401_UNAUTHORIZED)

        # Usuario registrado con clave correcta: se registra/reutiliza el dispositivo
        # y la sesion queda ligada a el.
        device, raw_device = register_device(request, user)
        get_token(request)  # forces the csrftoken cookie for the frontend
        response = Response(AuthenticatedUserSerializer(user).data)
        refresh = RefreshToken.for_user(user)
        refresh[DEVICE_CLAIM] = device.pk
        _set_auth_cookies(response, refresh)
        set_device_cookie(response, raw_device, user.pk)
        return response


class CsrfTokenView(APIView):
    """Provides the CSRF token to credentialed frontends on a separate origin."""
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class RefreshView(AuditLogMixin, APIView):
    """POST /auth/refresh/: invalida el refresh token anterior y emite cookies JWT nuevas."""
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH_NAME)
        if not raw:
            return Response({"detail": _("No active session.")}, status=status.HTTP_401_UNAUTHORIZED)
        try:
            old = RefreshToken(raw)
            user = User.objects.get(pk=old["user_id"], is_active=True)
            claimed_device = old.get(DEVICE_CLAIM)
            # Una sesion ligada a un dispositivo solo se renueva desde ese mismo dispositivo.
            if claimed_device is not None and find_device(request, user.pk, claimed_device) is None:
                log_unauthorized(request, "device_mismatch")
                return Response({"detail": _("Session expired.")}, status=status.HTTP_401_UNAUTHORIZED)
            old.blacklist()
        except (TokenError, User.DoesNotExist):
            return Response({"detail": _("Session expired.")}, status=status.HTTP_401_UNAUTHORIZED)

        # Sesiones emitidas antes de esta version no traen dispositivo: se registran aqui.
        device, raw_device = register_device(request, user)
        response = Response({"detail": "ok"})
        new_refresh = RefreshToken.for_user(user)
        new_refresh[DEVICE_CLAIM] = device.pk
        _set_auth_cookies(response, new_refresh)
        set_device_cookie(response, raw_device, user.pk)
        return response


class LogoutView(AuditLogMixin, APIView):
    """POST /auth/logout/: invalida el refresh token si existe y elimina las cookies de sesión."""
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH_NAME)
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _clear_auth_cookies(response)
        return response


class MeView(AuditLogMixin, APIView):
    """GET /auth/me/: devuelve el usuario de sesión, o null si no hay sesión."""

    permission_classes = [AllowAny]

    def get(self, request):
        get_token(request)
        if not request.user.is_authenticated:
            return Response(None)
        return Response(AuthenticatedUserSerializer(request.user).data)


class PasswordChangeView(AuditLogMixin, APIView):
    """POST /auth/password-change/: el usuario cambia su propia clave (pide la actual).

    Es la única ruta útil (además de me/logout) para una cuenta con la clave inicial: al cambiarla se levanta
    password_change_required y la cuenta ya puede usar la app (ver common.authentication).
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request, "target_user": request.user})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.password_change_required = False
        user.save(update_fields=["password", "password_change_required"])
        # Capa 21: se cierran las sesiones de los demás equipos; este conserva la suya con tokens nuevos.
        current_device = request.auth.get(DEVICE_CLAIM) if request.auth is not None else None
        revoke_all_sessions(user, keep_device_id=current_device)
        response = Response(AuthenticatedUserSerializer(user).data)
        refresh = RefreshToken.for_user(user)
        if current_device is not None:
            refresh[DEVICE_CLAIM] = current_device
        _set_auth_cookies(response, refresh)
        return response


class RegisterView(AuditLogMixin, generics.CreateAPIView):
    """POST /users/register/: permite que un superadmin cree una cuenta colaboradora."""

    serializer_class = RegisterSerializer
    permission_classes = [IsSuperAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class AdminUsersView(AuditLogMixin, APIView):
    """Lista usuarios y permite actualizar rol o restablecer contraseña."""
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        users = User.objects.all().order_by("username")
        return Response(UserSerializer(users, many=True).data)

    def patch(self, request, user_id):
        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return Response({"detail": _("User not found.")}, status=status.HTTP_404_NOT_FOUND)
        if "role" in request.data:
            role = request.data["role"]
            if role not in User.Role.values:
                return Response({"role": [_ ("Select a valid role.")]}, status=status.HTTP_400_BAD_REQUEST)
        if user.pk == request.user.pk and "role" in request.data and request.data["role"] != User.Role.SUPERADMIN:
            return Response({"detail": _("You cannot remove your own superadmin role.")}, status=status.HTTP_400_BAD_REQUEST)
        active = request.data.get("is_active", user.is_active)
        if "is_active" in request.data and not isinstance(active, bool):
            return Response({"is_active": [_ ("Expected a boolean value.")]}, status=status.HTTP_400_BAD_REQUEST)
        if "is_active" in request.data and active:
            return Response({"detail": _("This action only disables accounts.")}, status=status.HTTP_400_BAD_REQUEST)
        if user.pk == request.user.pk and not active:
            return Response({"detail": _("You cannot disable your own account.")}, status=status.HTTP_400_BAD_REQUEST)
        next_role = request.data.get("role", user.role)
        if user.role == User.Role.SUPERADMIN and user.is_active and (next_role != User.Role.SUPERADMIN or not active):
            other_active_admins = User.objects.filter(role=User.Role.SUPERADMIN, is_active=True).exclude(pk=user.pk).exists()
            if not other_active_admins:
                return Response({"detail": _("At least one active superadmin account must remain.")}, status=status.HTTP_400_BAD_REQUEST)
        user.role = next_role
        if "new_password" in request.data:
            serializer = PasswordChangeSerializer(data={"new_password": request.data["new_password"]}, context={"target_user": user})
            serializer.is_valid(raise_exception=True)
            user.set_password(serializer.validated_data["new_password"])
            # Restablecer a la clave inicial (conocida por todos) obliga a cambiarla otra vez; otra clave, no.
            user.password_change_required = serializer.validated_data["new_password"] == settings.DEFAULT_USER_PASSWORD
            reset_login_attempts(username=user.username)
            # Capa 21: quien tuviera una sesión abierta con la clave anterior queda fuera.
            revoke_all_sessions(user)
        if "is_active" in request.data:
            user.is_active = active
        user.save()
        return Response(UserSerializer(user).data)

    def delete(self, request, user_id):
        """Quita una cuenta. Si ya tiene evaluaciones (dadas o recibidas) no se borra: el historial se conserva."""
        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return Response({"detail": _("User not found.")}, status=status.HTTP_404_NOT_FOUND)
        if user.pk == request.user.pk:
            return Response({"detail": "No puedes quitar tu propia cuenta."}, status=status.HTTP_400_BAD_REQUEST)
        if user.role == User.Role.SUPERADMIN and user.is_active and not User.objects.filter(
            role=User.Role.SUPERADMIN, is_active=True
        ).exclude(pk=user.pk).exists():
            return Response({"detail": _("At least one active superadmin account must remain.")}, status=status.HTTP_400_BAD_REQUEST)
        if user.questions_given.exists() or user.questions_received.exists():
            return Response(
                {"detail": "Este usuario tiene evaluaciones registradas y no se puede quitar. Usa Inhabilitar."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            revoke_all_sessions(user)
            reset_login_attempts(username=user.username)
            user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class StaffImportView(AuditLogMixin, APIView):
    """POST /users/import/: superadmin importa personal desde Excel dentro de una transacción.

    Los documentos existentes se omiten; errores de formato se devuelven como HTTP 400.
    """

    permission_classes = [IsSuperAdmin]
    parser_classes = [MultiPartParser]

    def post(self, request):
        file = request.FILES.get("file")
        if file is None:
            return Response({"detail": _("Attach an Excel file (.xlsx).")}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_upload(file, allowed=(".xlsx",))
            with transaction.atomic():
                result = import_staff(file)
        except (StaffFileError, UploadRejected) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result)


class AreasView(AuditLogMixin, APIView):
    """GET /users/areas/: lista áreas activas para sugerencias del formulario de registro."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        areas = (
            User.objects.filter(role__in=User.PARTICIPANT_ROLES, is_active=True)
            .exclude(area="")
            .order_by("area")
            .values_list("area", flat=True)
            .distinct()
        )
        return Response([area for area in areas if not is_removed_area(area)])


class StaffCandidatesView(AuditLogMixin, APIView):
    """GET /users/staff-candidates/: jefe o superadmin consulta personas activas que pueden evaluarse."""

    permission_classes = [IsBossOrSuperAdmin]

    def get(self, request):
        staff = (
            User.objects.filter(
                role__in=User.PARTICIPANT_ROLES,
                is_active=True,
            )
            .exclude(area="")
            .order_by("first_name", "last_name", "id")
            .values("id", "first_name", "last_name", "area")
        )
        return Response([person for person in staff if not is_removed_area(person["area"])])


class EvaluatorsView(AuditLogMixin, APIView):
    """GET /users/evaluators/: jefe o superadmin consulta colaboradores activos para programar evaluadores."""

    permission_classes = [IsBossOrSuperAdmin]

    def get(self, request):
        evaluators = (
            User.objects.filter(role__in=User.PARTICIPANT_ROLES, is_active=True)
            .exclude(area="")
            .order_by("first_name", "last_name", "id")
            .values("id", "first_name", "last_name", "area")
        )
        return Response([person for person in evaluators if not is_removed_area(person["area"])])


class CollaboratorsView(generics.ListAPIView):
    """GET /users/collaborators/: lista compañeros activos de la misma área, excluyendo al usuario actual."""

    serializer_class = UserSerializer
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        # Sin area asignada no se lista a nadie, para no exponer colaboradores de otras areas.
        qs = User.objects.filter(role__in=User.PARTICIPANT_ROLES, is_active=True).exclude(pk=user.pk)
        return qs.filter(area=user.area) if user.area else qs.none()
