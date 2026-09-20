"""
Panel de plataforma: alta de empresas sin desplegar a mano.

Hasta ahora, dar de alta una empresa era crear un despliegue nuevo (una
variable de entorno o una entrada en tenants.json) a mano. Este módulo guarda
cada empresa como un JSON en un bucket de "control", separado de los buckets
de las empresas, para que una sola instancia pueda dar de alta clientes en
caliente.

Si no se configuran las variables CONTROL_*, el panel de plataforma queda
desactivado y el sistema sigue funcionando exactamente igual que antes
(TENANTS_JSON o variables de entorno), sin romper nada.
"""

import re
import threading
import time
import unicodedata

from .config import StorageConfig, _tenant_from_dict, tenant_from_env
from .storage import Storage

TENANTS_PREFIX = "empresas"
ADMINS_KEY = "plataforma/administradores.json"
DYNAMIC_TTL = 30  # segundos

_dynamic_cache = {"tenants": None, "at": 0.0}
_dynamic_lock = threading.Lock()


def _env(name, default=""):
    import os
    value = os.getenv(name)
    return value if value not in (None, "") else default


def control_storage():
    """Bucket donde vive el registro de empresas. None si no está configurado."""
    bucket = _env("CONTROL_BUCKET")
    if not bucket:
        return None
    return Storage(StorageConfig(
        bucket=bucket,
        endpoint=_env("CONTROL_ENDPOINT"),
        region=_env("CONTROL_REGION"),
        access_key_id=_env("CONTROL_ACCESS_KEY_ID"),
        secret_access_key=_env("CONTROL_SECRET_ACCESS_KEY"),
    ))


def is_available():
    return control_storage() is not None


def _slug(value):
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")


def _tenant_key(tenant_id):
    return f"{TENANTS_PREFIX}/{tenant_id}.json"


def load_dynamic_tenants():
    """
    {tenant_id: Tenant} de las empresas dadas de alta desde el panel.
    Se cachea unos segundos para no listar el bucket en cada petición.
    """
    storage = control_storage()
    if storage is None:
        return {}

    with _dynamic_lock:
        cache = _dynamic_cache
        if cache["tenants"] is not None and time.time() - cache["at"] < DYNAMIC_TTL:
            return cache["tenants"]

    base = tenant_from_env()
    tenants = {}
    for objeto in storage.list_objects(prefix=f"{TENANTS_PREFIX}/"):
        if not objeto["name"].endswith(".json"):
            continue
        data = storage.get_json(objeto["name"])
        if not data or not data.get("id"):
            continue
        tenants[data["id"]] = _tenant_from_dict(data["id"], data, base)

    with _dynamic_lock:
        _dynamic_cache["tenants"] = tenants
        _dynamic_cache["at"] = time.time()
    return tenants


def invalidate_dynamic_cache():
    with _dynamic_lock:
        _dynamic_cache["tenants"] = None


def list_tenant_records():
    """Lista cruda (dicts) de las empresas dadas de alta, para el panel."""
    storage = control_storage()
    if storage is None:
        return []
    registros = []
    for objeto in storage.list_objects(prefix=f"{TENANTS_PREFIX}/"):
        if not objeto["name"].endswith(".json"):
            continue
        data = storage.get_json(objeto["name"])
        if data:
            registros.append(data)
    registros.sort(key=lambda t: t.get("created_at", ""), reverse=True)
    return registros


def get_tenant_record(tenant_id):
    storage = control_storage()
    if storage is None:
        return None
    return storage.get_json(_tenant_key(tenant_id))


class AltaInvalida(ValueError):
    """Los datos de la nueva empresa no se pueden guardar tal cual."""


def create_tenant(datos):
    """
    Da de alta una empresa nueva: guarda su configuración en el bucket de
    control y crea su primer usuario administrador en su propio bucket.

    datos: dict con company_name, host/subdominio, storage (bucket, endpoint,
    region, access_key_id, secret_access_key), plan, y el admin inicial
    (admin_name, admin_email, admin_password).
    """
    from datetime import datetime, timezone
    from . import users

    storage = control_storage()
    if storage is None:
        raise AltaInvalida("El panel de plataforma no está configurado (faltan las variables CONTROL_*)")

    nombre_empresa = (datos.get("company_name") or "").strip()
    if not nombre_empresa:
        raise AltaInvalida("El nombre de la empresa no puede estar vacío")

    tenant_id = _slug(datos.get("id") or nombre_empresa)
    if not tenant_id:
        raise AltaInvalida("No se pudo generar un identificador para la empresa")
    if get_tenant_record(tenant_id):
        raise AltaInvalida(f"Ya existe una empresa con el identificador '{tenant_id}'")

    storage_datos = datos.get("storage") or {}
    for campo in ("bucket", "endpoint", "region", "access_key_id", "secret_access_key"):
        if not storage_datos.get(campo):
            raise AltaInvalida(f"Falta el dato de almacenamiento '{campo}'")

    admin_name = (datos.get("admin_name") or "").strip()
    admin_email = (datos.get("admin_email") or "").strip()
    admin_password = datos.get("admin_password") or ""
    if not (admin_name and admin_email and admin_password):
        raise AltaInvalida("Faltan los datos del administrador inicial (nombre, correo y contraseña)")

    registro = {
        "id": tenant_id,
        "company_name": nombre_empresa,
        "host": (datos.get("host") or "").strip(),
        "public_url": (datos.get("public_url") or "").strip(),
        "plan": datos.get("plan") or "basico",
        "active": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "storage": storage_datos,
        "qr": datos.get("qr") or {},
        "branding": {
            "company_name": nombre_empresa,
            "logo_url": datos.get("logo_url") or "/static/img/logo.svg",
            "primary_color": datos.get("primary_color") or "#FFD760",
            "accent_color": datos.get("accent_color") or "#4A6FA5",
        },
        "signing": datos.get("signing") or {},
    }

    # Crear el usuario administrador en el bucket propio de la nueva empresa,
    # para confirmar que las credenciales del bucket funcionan antes de
    # guardar el alta.
    base = tenant_from_env()
    tenant = _tenant_from_dict(tenant_id, registro, base)
    tenant_storage = Storage(tenant.storage)
    try:
        admin = users.create_user(tenant_storage, admin_name, admin_email, admin_password, role="admin")
    except users.UsuarioInvalido as error:
        raise AltaInvalida(str(error)) from error
    except Exception as error:
        raise AltaInvalida(f"No se pudo conectar con el almacenamiento de la empresa: {error}") from error

    storage.put_json(_tenant_key(tenant_id), registro)
    invalidate_dynamic_cache()

    return tenant, admin


def set_tenant_active(tenant_id, active):
    storage = control_storage()
    if storage is None:
        return None
    registro = get_tenant_record(tenant_id)
    if not registro:
        return None
    registro["active"] = bool(active)
    storage.put_json(_tenant_key(tenant_id), registro)
    invalidate_dynamic_cache()
    return registro


# ----- administradores de la plataforma (dueños del negocio, no de una empresa) -----


def platform_storage_or_none():
    return control_storage()
