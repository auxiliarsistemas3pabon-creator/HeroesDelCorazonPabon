"""Panel /django-admin/ solo para superusuarios.

- Sin sesión: se muestra el login de Django (como siempre).
- El login solo acepta cuentas activas con is_superuser. Una cuenta staff que no sea superusuario recibe el mismo
  mensaje que una clave incorrecta (no revela que la cuenta existe).
- Con sesión pero sin ser superusuario (p. ej. una sesión staff anterior o una cuenta degradada): cualquier página del
  panel, incluido el login, responde 403 "Acceso no autorizado." y queda en la auditoría.
"""
from functools import update_wrapper

from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.shortcuts import render


def is_panel_user(user) -> bool:
    return bool(user and user.is_authenticated and user.is_active and user.is_superuser)


def unauthorized(request):
    from .security import log_unauthorized

    log_unauthorized(request, "django_admin")
    response = render(request, "security/unauthorized.html", status=403)
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response


class SuperuserAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise self.get_invalid_login_error()


class SuperuserAdminSite(AdminSite):
    login_form = SuperuserAuthenticationForm

    def has_permission(self, request):
        return is_panel_user(request.user)

    def admin_view(self, view, cacheable=False):
        protected = super().admin_view(view, cacheable)

        def inner(request, *args, **kwargs):
            if request.user.is_authenticated and not self.has_permission(request):
                return unauthorized(request)
            return protected(request, *args, **kwargs)

        return update_wrapper(inner, protected)

    def login(self, request, extra_context=None):
        if request.user.is_authenticated and not self.has_permission(request):
            return unauthorized(request)
        return super().login(request, extra_context)
