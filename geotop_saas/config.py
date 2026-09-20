"""
Configuración por empresa (tenant).

Una misma base de código sirve para dos modos de despliegue:

1. Un despliegue por empresa (el más simple, ideal para Vercel):
   las variables de entorno B2_*, QR_* y demás describen a la única
   empresa del despliegue.

2. Un solo despliegue multiempresa:
   la variable TENANTS_JSON (o el archivo tenants.json) contiene la lista
   de empresas y cada una se resuelve por su subdominio:
   geotop.certifica.app -> tenant "geotop"

Así se puede empezar con un despliegue por cliente y pasar a multiempresa
sin reescribir la aplicación.
"""

import json
import os
import threading
import time
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class StorageConfig:
    """Bucket S3 compatible (Backblaze B2, Cloudflare R2, AWS S3...)."""
    bucket: str
    endpoint: str
    region: str
    access_key_id: str
    secret_access_key: str
    # Prefijo donde se guardan los certificados finales
    prefix: str = "certificados"
    # Prefijo temporal donde el navegador sube el original antes de procesarlo
    incoming_prefix: str = "_entrada"


@dataclass(frozen=True)
class QRConfig:
    """Posición y tamaño del QR sobre el certificado, en puntos PDF."""
    x: float = 490
    y: float = 667
    size: float = 53
    # 'first' o 'last': página donde se estampa el QR
    page: str = "first"
    # Plantilla en blanco para imprimir el QR sobre un papel ya emitido
    blank_template: str = "static/blank_template.pdf"


@dataclass(frozen=True)
class SigningConfig:
    """
    Firma digital PAdES. El certificado .p12 de la empresa nunca se guarda
    en el repositorio: llega en base64 por variable de entorno.
    """
    enabled: bool = False
    p12_base64: str = ""
    p12_password: str = ""
    # Sello de tiempo (RFC 3161). Sin él la firma vale, pero no acredita cuándo se hizo.
    timestamp_url: str = ""
    reason: str = "Emision de certificado"
    location: str = ""
    # Campo visible de firma sobre el PDF (opcional)
    visible: bool = False
    visible_x: float = 60
    visible_y: float = 60
    visible_width: float = 180
    visible_height: float = 60


@dataclass(frozen=True)
class AuthConfig:
    """
    Acceso al panel. La versión anterior no tenía ninguno: cualquiera con la
    dirección podía subir o borrar certificados.
    """
    # Contraseña en claro (cómoda para empezar) o su hash de werkzeug
    password: str = ""
    password_hash: str = ""

    @property
    def enabled(self):
        return bool(self.password or self.password_hash)


@dataclass(frozen=True)
class BrandingConfig:
    """
    Marca de la empresa que emite los certificados.

    Sin logo cargado no se muestra ninguno: la interfaz dibuja un monograma
    con las iniciales de la empresa. Antes, el valor por defecto era el logo
    de GEOTOP, así que toda empresa nueva arrancaba con la marca de otra.
    """
    company_name: str = "Certificados"
    logo_url: str = ""
    primary_color: str = "#E0A82E"
    accent_color: str = "#2E5E8C"


@dataclass(frozen=True)
class PlatformBrand:
    """
    Marca del producto. Firma el panel y, sobre todo, la página de
    verificación: para quien escanea el QR es el respaldo de que el
    certificado lo emitió un sistema y no un PDF suelto.
    """
    name: str = "Certinube"
    tagline: str = "Certificados en la nube"
    url: str = ""


def platform_brand():
    return PlatformBrand(
        name=_env("PLATFORM_BRAND_NAME", "Certinube"),
        tagline=_env("PLATFORM_BRAND_TAGLINE", "Certificados en la nube"),
        url=_env("PLATFORM_BRAND_URL", ""),
    )


@dataclass(frozen=True)
class Tenant:
    id: str
    storage: StorageConfig
    qr: QRConfig = field(default_factory=QRConfig)
    signing: SigningConfig = field(default_factory=SigningConfig)
    branding: BrandingConfig = field(default_factory=BrandingConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    # Dominio propio, si la empresa lo tiene
    host: str = ""
    # URL pública de la app, usada para armar el enlace del QR
    public_url: str = ""
    # Plan de suscripción. "manual" = despliegue propio, sin límites ni cobro
    # (empresa única por variables de entorno). Las que se dan de alta desde
    # el panel de plataforma reciben un plan real (ver billing.py).
    plan: str = "manual"
    # Se apaga si la suscripción se vence o el panel de plataforma la suspende
    active: bool = True

    def verification_url(self, certificate_id):
        """
        El QR apunta a la página de verificación de la app, no al archivo del
        bucket. Así el enlace sobrevive aunque el archivo se mueva, se puede
        revocar un certificado y queda registro de cada consulta.
        """
        base = (self.public_url or "").rstrip("/")
        return base + "/v/" + certificate_id


def _env(name, default=""):
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _float_env(name, default):
    try:
        return float(_env(name, default))
    except (TypeError, ValueError):
        return default


def _bool_env(name, default=False):
    value = _env(name, "").strip().lower()
    if value in ("1", "true", "si", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    return default


def tenant_from_env(tenant_id=None):
    """Empresa única descrita por variables de entorno (compatible con el .env actual)."""
    storage = StorageConfig(
        bucket=_env("B2_BUCKET_NAME"),
        endpoint=_env("B2_ENDPOINT"),
        region=_env("B2_REGION"),
        access_key_id=_env("B2_ACCESS_KEY_ID"),
        secret_access_key=_env("B2_SECRET_ACCESS_KEY"),
        prefix=_env("STORAGE_PREFIX", "certificados"),
    )
    qr = QRConfig(
        x=_float_env("QR_X", 490),
        y=_float_env("QR_Y", 667),
        size=_float_env("QR_SIZE", 53),
        page=_env("QR_PAGE", "first"),
    )
    signing = SigningConfig(
        enabled=_bool_env("SIGNING_ENABLED", False),
        p12_base64=_env("SIGNING_P12_BASE64"),
        p12_password=_env("SIGNING_P12_PASSWORD"),
        timestamp_url=_env("SIGNING_TIMESTAMP_URL"),
        reason=_env("SIGNING_REASON", "Emision de certificado"),
        location=_env("SIGNING_LOCATION"),
        visible=_bool_env("SIGNING_VISIBLE", False),
    )
    auth = AuthConfig(
        password=_env("ADMIN_PASSWORD"),
        password_hash=_env("ADMIN_PASSWORD_HASH"),
    )
    branding = BrandingConfig(
        company_name=_env("COMPANY_NAME", "Certificados"),
        logo_url=_env("COMPANY_LOGO_URL", ""),
        primary_color=_env("COMPANY_PRIMARY_COLOR", "#E0A82E"),
        accent_color=_env("COMPANY_ACCENT_COLOR", "#2E5E8C"),
    )
    return Tenant(
        id=tenant_id or _env("TENANT_ID", "default"),
        storage=storage,
        qr=qr,
        signing=signing,
        branding=branding,
        auth=auth,
        host=_env("TENANT_HOST"),
        public_url=_env("PUBLIC_URL"),
    )


def _merge(base_section, data):
    """Combina los valores por defecto con lo que define la empresa."""
    known = {k: v for k, v in (data or {}).items() if hasattr(base_section, k)}
    return replace(base_section, **known) if known else base_section


def _tenant_from_dict(tenant_id, data, base):
    return Tenant(
        id=tenant_id,
        storage=_merge(base.storage, data.get("storage")),
        qr=_merge(base.qr, data.get("qr")),
        signing=_merge(base.signing, data.get("signing")),
        branding=_merge(base.branding, data.get("branding")),
        auth=_merge(base.auth, data.get("auth")),
        host=data.get("host", ""),
        public_url=data.get("public_url", base.public_url),
        plan=data.get("plan", base.plan),
        active=data.get("active", True),
    )


def apply_overrides(tenant, overrides):
    """
    Aplica ajustes guardados desde el panel (posición del QR, colores de
    marca, firma) sobre la configuración base que vino de variables de
    entorno o del panel de plataforma. Solo cambia los campos presentes en
    'overrides'; el resto queda igual.
    """
    if not overrides:
        return tenant
    return replace(
        tenant,
        qr=_merge(tenant.qr, overrides.get("qr")),
        branding=_merge(tenant.branding, overrides.get("branding")),
        signing=_merge(tenant.signing, overrides.get("signing")),
    )


_tenant_state_cache = {}
_tenant_state_lock = threading.Lock()
TENANT_STATE_TTL = 20  # segundos


def tenant_state(tenant, storage):
    """
    Datos de la empresa que no vienen de variables de entorno: ajustes
    guardados desde el panel y la lista de usuarios con nombre. Se cachean
    unos segundos para no leer el bucket en cada petición.
    """
    with _tenant_state_lock:
        cacheado = _tenant_state_cache.get(tenant.id)
        if cacheado and time.time() - cacheado[0] < TENANT_STATE_TTL:
            return cacheado[1]

    from . import users  # import diferido: evita un ciclo de imports

    estado = {
        "overrides": storage.get_json(OVERRIDES_KEY) or {},
        "users": users.list_users(storage),
    }
    with _tenant_state_lock:
        _tenant_state_cache[tenant.id] = (time.time(), estado)
    return estado


def invalidate_tenant_state(tenant_id):
    """Se llama tras guardar ajustes o cambiar usuarios, para que se vean sin esperar el TTL."""
    with _tenant_state_lock:
        _tenant_state_cache.pop(tenant_id, None)


OVERRIDES_KEY = "_config/overrides.json"


def save_overrides(storage, tenant_id, cambios):
    """
    Guarda ajustes hechos desde el panel (posición del QR, marca, logo) sobre
    los que ya estaban, y los deja visibles de inmediato.
    """
    actuales = storage.get_json(OVERRIDES_KEY) or {}
    for seccion, valores in cambios.items():
        actuales.setdefault(seccion, {}).update(valores)
    storage.put_json(OVERRIDES_KEY, actuales)
    invalidate_tenant_state(tenant_id)
    return actuales


def resolve_tenant_with_state(tenant, storage):
    """Resuelve la empresa con sus overrides aplicados y su lista de usuarios."""
    estado = tenant_state(tenant, storage)
    return apply_overrides(tenant, estado["overrides"]), estado


def load_tenants():
    """
    Devuelve {tenant_id: Tenant}.
    Sin TENANTS_JSON ni tenants.json, se usa la empresa única del entorno.
    """
    base = tenant_from_env()
    raw = _env("TENANTS_JSON")

    if not raw:
        path = _env("TENANTS_FILE", "tenants.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as handle:
                raw = handle.read()

    if not raw:
        return {base.id: base}

    data = json.loads(raw)
    if isinstance(data, dict):
        data = [dict(item, id=key) for key, item in data.items()]

    tenants = {}
    for item in data:
        tenant_id = item.get("id")
        if tenant_id:
            tenants[tenant_id] = _tenant_from_dict(tenant_id, item, base)
    return tenants or {base.id: base}


def resolve_tenant(tenants, host, default_id=None):
    """
    Busca la empresa por dominio propio o por subdominio.
    'geotop.certifica.app' -> tenant 'geotop'
    """
    if len(tenants) == 1:
        return next(iter(tenants.values()))

    hostname = (host or "").split(":")[0].lower()

    for tenant in tenants.values():
        if tenant.host and tenant.host.lower() == hostname:
            return tenant

    subdomain = hostname.split(".")[0]
    if subdomain in tenants:
        return tenants[subdomain]

    default_id = default_id or _env("DEFAULT_TENANT_ID")
    if default_id and default_id in tenants:
        return tenants[default_id]
    return None
