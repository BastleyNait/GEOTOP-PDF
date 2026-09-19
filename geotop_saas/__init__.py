"""
Aplicación Flask multiempresa.

La misma aplicación funciona en tres escenarios:

    - Servidor propio (la VM actual, con systemd y nginx).
    - Un despliegue en Vercel por empresa, con sus variables de entorno.
    - Un solo despliegue en Vercel para varias empresas, resueltas por subdominio.

No escribe nada en disco, así que puede correr en funciones serverless.
"""

import logging
import os

from flask import Flask, g, request

from .config import load_tenants, resolve_tenant
from .storage import CachedStorage

logger = logging.getLogger(__name__)

_storages = {}


def get_storage(tenant):
    """Un acceso al bucket por empresa, reutilizado entre peticiones."""
    storage = _storages.get(tenant.id)
    if storage is None:
        ttl = int(os.getenv("LISTING_CACHE_TTL", "60"))
        storage = CachedStorage(tenant.storage, ttl=ttl)
        _storages[tenant.id] = storage
    return storage


def create_app():
    app = Flask(
        __name__,
        static_folder=os.path.join(os.path.dirname(os.path.dirname(__file__)), "static"),
        static_url_path="/static",
        template_folder="templates",
    )

    # En serverless la clave debe ser fija: si se genera al azar en cada
    # arranque, las sesiones se cierran solas entre una petición y otra.
    app.secret_key = os.getenv("FLASK_SECRET_KEY") or os.urandom(32)
    if not os.getenv("FLASK_SECRET_KEY"):
        logger.warning(
            "FLASK_SECRET_KEY no está definida: las sesiones se perderán al reiniciar"
        )

    app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_MB", "16")) * 1024 * 1024
    app.config["TENANTS"] = load_tenants()
    app.config["PROCESS_TIMEOUT_SECONDS"] = int(os.getenv("PROCESS_TIMEOUT_SECONDS", "50"))

    @app.before_request
    def _resolve_tenant():
        tenants = app.config["TENANTS"]
        tenant = resolve_tenant(tenants, request.host)
        if tenant is None:
            return ("Empresa no encontrada para este dominio", 404)
        g.tenant = tenant
        g.storage = get_storage(tenant)
        return None

    @app.context_processor
    def _inject_tenant():
        tenant = getattr(g, "tenant", None)
        return {
            "tenant": tenant,
            "branding": tenant.branding if tenant else None,
        }

    from .auth import bp as auth_bp
    from .api import bp as api_bp
    from .web import bp as web_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(web_bp)

    @app.errorhandler(413)
    def _too_large(_error):
        return (
            "El archivo supera el tamaño máximo permitido. "
            "Los archivos grandes se suben directo al bucket desde el navegador.",
            413,
        )

    return app
