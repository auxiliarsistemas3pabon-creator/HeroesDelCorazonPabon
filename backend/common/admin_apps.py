"""AppConfig del admin de Django (se importa antes que los modelos: aquí no puede importarse nada que los cargue)."""
from django.contrib.admin.apps import AdminConfig


class SuperuserAdminConfig(AdminConfig):
    # Panel /django-admin/ solo para superusuarios.
    default_site = "common.admin_site.SuperuserAdminSite"
