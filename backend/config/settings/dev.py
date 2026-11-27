"""
Settings de desarrollo local.
"""
import os

from .base import *  # noqa: F401,F403
from .base import INSTALLED_APPS, MIDDLEWARE

DEBUG = True

# Debug toolbar: solo con DJANGO_DEBUG_TOOLBAR=True. Instrumenta cada consulta SQL de cada petición y
# hacía más lenta la API en la intranet (ver reportes_pruebas_QA/REPORTE_LATENCIA_INTRANET.txt).
if os.getenv("DJANGO_DEBUG_TOOLBAR", "False").lower() in ("1", "true", "yes"):
    try:
        import debug_toolbar  # noqa: F401

        INSTALLED_APPS += ["debug_toolbar"]
        MIDDLEWARE = [
            "debug_toolbar.middleware.DebugToolbarMiddleware",
            *MIDDLEWARE,
        ]
        INTERNAL_IPS = ["127.0.0.1", "localhost"]
    except ImportError:
        pass

# Intranet: el navegador entra por Vite (HTTPS :5173), que reenvía al backend y REEMPLAZA
# X-Forwarded-For con la IP real del equipo. El backend solo escucha en 127.0.0.1, así que
# nadie puede enviarle esa cabecera directamente. Sin esto axes vería a todos como 127.0.0.1.
AXES_IPWARE_META_PRECEDENCE_ORDER = ("HTTP_X_FORWARDED_FOR", "REMOTE_ADDR")

# Orígenes explícitos + credenciales. CORS_ALLOW_ALL_ORIGINS=True manda
# Access-Control-Allow-Origin: * y el navegador bloquea withCredentials.
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOW_CREDENTIALS = True

# CSP relajada en dev: debug_toolbar y el navegador de la API de DRF inyectan
# estilos/scripts inline que la CSP estricta de base.py bloquearía.
CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": ["'self'"],
        "img-src": ["'self'", "data:"],
        "style-src": ["'self'", "'unsafe-inline'"],
        "script-src": ["'self'", "'unsafe-inline'"],
        "frame-ancestors": ["'none'"],
        "object-src": ["'none'"],
    }
}
