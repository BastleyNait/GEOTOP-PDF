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

from flask import Flask, g, render_template, request, session

from .config import load_tenants, platform_brand, resolve_tenant, resolve_tenant_with_state
from .storage import CachedStorage
from . import sitio

logger = logging.getLogger(__name__)

_storages = {}

# Rutas que no pertenecen a ninguna empresa: el panel de plataforma (da de
# alta empresas) y los webhooks de servicios externos (traen su propio id
# de empresa en el payload, no en el dominio).
TENANT_LESS_PREFIXES = ("/plataforma", "/webhooks/", "/producto")


def get_storage(tenant):
    """Un acceso al bucket por empresa, reutilizado entre peticiones."""
    storage = _storages.get(tenant.id)
    if storage is None:
        ttl = int(os.getenv("LISTING_CACHE_TTL", "60"))
        storage = CachedStorage(tenant.storage, ttl=ttl)
        _storages[tenant.id] = storage
    return storage


def get_tenants():
    """Empresas por variables de entorno / TENANTS_JSON, más las dadas de
    alta desde el panel de plataforma (si CONTROL_BUCKET está configurado)."""
    from . import control

    tenants = dict(load_tenants())
    tenants.update(control.load_dynamic_tenants())
    return tenants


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
    app.config["PROCESS_TIMEOUT_SECONDS"] = int(os.getenv("PROCESS_TIMEOUT_SECONDS", "50"))

    @app.before_request
    def _resolve_tenant():
        if request.path.startswith(TENANT_LESS_PREFIXES):
            return None

        # En el dominio propio de la plataforma, la raíz es la página del producto
        if sitio.es_host_del_sitio(request.host):
            if request.path == "/":
                return sitio.landing()
            if not request.path.startswith("/static/"):
                return render_template("sitio/sin_empresa.html", marca=platform_brand()), 404
            return None

        tenants = get_tenants()
        tenant = resolve_tenant(tenants, request.host)
        if tenant is None:
            return render_template("sitio/sin_empresa.html", marca=platform_brand()), 404

        storage = get_storage(tenant)
        tenant, estado = resolve_tenant_with_state(tenant, storage)

        if not tenant.active:
            return render_template("suspendida.html", tenant=tenant, branding=tenant.branding), 402

        g.tenant = tenant
        g.storage = storage
        g.tenant_has_users = bool(estado["users"])
        g.tenant_overrides = estado["overrides"]
        g.user = None

        if session.get("tenant_id") == tenant.id:
            user_id = session.get("user_id")
            if user_id:
                g.user = next(
                    (u for u in estado["users"] if u["id"] == user_id and u.get("active", True)),
                    None,
                )
        return None

    # Las fechas se guardan en UTC y se muestran en la hora local de la empresa.
    # Los nombres de los meses van escritos a mano: locale.setlocale no es
    # fiable en Windows, que es donde corre el servidor propio.
    MESES = (
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    )

    def _a_local(valor):
        from datetime import datetime, timedelta

        if not valor:
            return None
        try:
            momento = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        except ValueError:
            return None
        return momento + timedelta(hours=int(os.getenv("TIMEZONE_OFFSET_HOURS", "-5")))

    @app.template_filter("fecha_larga")
    def _fecha_larga(valor):
        momento = _a_local(valor)
        if not momento:
            return "—"
        return f"{momento.day} de {MESES[momento.month - 1]} de {momento.year}, {momento:%H:%M}"

    @app.template_filter("firmante")
    def _firmante(valor):
        """
        "Common Name: X, Organization: Y, Country: PE" -> "X · PE".
        La organización se agrega solo si no está ya dentro del nombre.
        """
        import re

        texto = str(valor or "").strip()
        partes = dict(re.findall(r"([A-Za-z][A-Za-z ]*?):\s*(.+?)(?=,\s*[A-Za-z][A-Za-z ]*?:|$)", texto))
        if not partes:
            return texto
        nombre = partes.get("Common Name", "").strip()
        organizacion = partes.get("Organization", "").strip()
        pais = partes.get("Country", "").strip()
        trozos = [nombre] if nombre else []
        if organizacion and organizacion.lower() not in nombre.lower():
            trozos.append(organizacion)
        if pais:
            trozos.append(pais)
        return " · ".join(trozos) or texto

    @app.template_filter("fecha_corta")
    def _fecha_corta(valor):
        momento = _a_local(valor)
        return f"{momento:%d/%m/%Y %H:%M}" if momento else "—"

    @app.context_processor
    def _inject_tenant():
        tenant = getattr(g, "tenant", None)
        return {
            "tenant": tenant,
            "branding": tenant.branding if tenant else None,
            "current_user": getattr(g, "user", None),
            # Marca del producto: firma el panel y respalda la página de verificación
            "marca": platform_brand(),
        }

    from .auth import bp as auth_bp
    from .api import bp as api_bp
    from .web import bp as web_bp
    from .plataforma import bp as plataforma_bp
    from .webhooks import bp as webhooks_bp
    from .sitio import bp as sitio_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(web_bp)
    app.register_blueprint(plataforma_bp)
    app.register_blueprint(webhooks_bp)
    app.register_blueprint(sitio_bp)

    @app.errorhandler(413)
    def _too_large(_error):
        return (
            "El archivo supera el tamaño máximo permitido. "
            "Los archivos grandes se suben directo al bucket desde el navegador.",
            413,
        )

    return app
