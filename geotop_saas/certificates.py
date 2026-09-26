"""
Servicio de certificados: todo el proceso de un documento, en memoria.

Flujo nuevo (una sola pasada por la impresora):

    1. Se sube el PDF con los datos del certificado.
    2. El sistema le estampa el QR y lo firma digitalmente.
    3. Queda guardado y disponible. Si se necesita papel, se imprime una vez,
       ya con la firma y el QR.

Flujo anterior, que se mantiene para quien todavía firma y sella a mano:

    1. Se imprime el certificado con los datos.
    2. Se firma, se sella y se escanea.
    3. Se sube el escaneo y el sistema le pone el QR.
    4. Se imprime el PDF "en blanco con QR" encima del papel ya emitido.

El registro de cada certificado se guarda como un JSON en el mismo bucket,
así que el sistema no necesita base de datos para funcionar.
"""

import hashlib
import logging
import re
import unicodedata
import uuid
from datetime import datetime, timezone

from . import pdf_tools, signing, stamps
from .storage import safe_key

logger = logging.getLogger(__name__)

# Prefijos internos: no son carpetas de la empresa y no se muestran.
# Por convención, todo lo que el sistema guarda para sí mismo empieza con
# guion bajo (_registro, _entrada, _usuarios, _actividad, _facturacion,
# _config...). is_internal() detecta esto por convención, no por una lista
# de prefijos: así un prefijo interno nuevo no se cuela en el explorador de
# certificados como pasó con _usuarios/ y _actividad/ (exponía y dejaba
# borrar el índice de usuarios y el registro de actividad).
REGISTRY_PREFIX = "_registro"
PLACEHOLDER = ".folder_placeholder"


def new_certificate_id():
    """Identificador corto que va dentro del QR."""
    return uuid.uuid4().hex[:12]


def record_key(certificate_id):
    return f"{REGISTRY_PREFIX}/{certificate_id}.json"


def pointer_key(key):
    """
    Puntero de archivo a certificado. Permite encontrar el registro de un
    archivo sin recorrer todo el bucket, que con miles de certificados sería
    lentísimo.
    """
    huella = hashlib.sha1(key.encode("utf-8")).hexdigest()
    return f"{REGISTRY_PREFIX}/porclave/{huella}.json"


def _slug(value):
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]", "_", ascii_value).strip("_")


def build_key(folder, filename, prefix="certificados"):
    """Ruta final del archivo dentro del bucket."""
    base = filename.rsplit(".", 1)[0]
    nombre = f"{_slug(base)}.pdf"
    carpeta = safe_key(folder or prefix).strip("/")
    return f"{carpeta}/{nombre}" if carpeta else nombre


def is_internal(key):
    primer_segmento = key.split("/", 1)[0]
    return primer_segmento.startswith("_") or key.endswith(PLACEHOLDER)


def _con_estampas(storage, documento):
    """
    Estampa el sello y la firma manuscrita de la empresa (si cargó alguna),
    antes del QR y de la firma digital. Una capa que no se pueda leer del
    bucket se ignora en vez de romper la emisión del certificado.
    """
    capas = []
    for estampa in stamps.list_stamps(storage):
        try:
            contenido = storage.get_bytes(estampa["key"])
        except Exception:
            logger.warning("No se pudo leer la estampa %s, se omite", estampa.get("id"))
            continue
        capas.append({
            "content": contenido,
            "x": estampa["x"], "y": estampa["y"],
            "width": estampa["width"], "height": estampa["height"],
            "page": estampa.get("page", "first"),
        })

    if not capas:
        return documento
    return pdf_tools.stamp_images(documento, capas)


def process(storage, tenant, pdf_parts, filename, folder=None, sign=True):
    """
    Procesa uno o varios PDFs y devuelve el registro del certificado.

    pdf_parts: lista de PDFs en bytes. Si hay más de uno se combinan, y el QR
    va sobre el primero, igual que antes.
    """
    if not pdf_parts:
        raise ValueError("No se recibió ningún PDF")

    documento = pdf_parts[0] if len(pdf_parts) == 1 else pdf_tools.merge(pdf_parts)
    documento = _con_estampas(storage, documento)

    certificate_id = new_certificate_id()
    url_verificacion = tenant.verification_url(certificate_id)

    con_qr = pdf_tools.stamp_qr(documento, url_verificacion, tenant.qr)

    info_firma = {"signed": False, "reason": "firma digital no activada"}
    if sign:
        con_qr, info_firma = signing.sign_if_enabled(con_qr, tenant.signing)

    key = build_key(folder, filename, tenant.storage.prefix)
    storage.put_bytes(key, con_qr, content_type="application/pdf")

    registro = {
        "id": certificate_id,
        "tenant": tenant.id,
        "key": key,
        "filename": filename,
        "folder": "/".join(key.split("/")[:-1]),
        "size": len(con_qr),
        "pages": pdf_tools.page_count(con_qr),
        # La huella permite comprobar que un PDF descargado es exactamente el emitido
        "sha256": hashlib.sha256(con_qr).hexdigest(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "verification_url": url_verificacion,
        "signature": info_firma,
        "revoked": False,
    }
    storage.put_json(record_key(certificate_id), registro)
    storage.put_json(pointer_key(key), {"id": certificate_id})

    logger.info(
        "Certificado %s emitido (%s, firmado=%s)",
        certificate_id, key, info_firma.get("signed"),
    )
    return registro


def blank_with_qr(tenant, certificate_id, template_bytes):
    """
    PDF en blanco con el QR, para imprimirlo sobre un certificado ya emitido
    en papel. Es el puente con el proceso anterior mientras la empresa
    adopta la firma digital.
    """
    return pdf_tools.blank_with_qr(
        template_bytes, tenant.verification_url(certificate_id), tenant.qr
    )


def get_record(storage, certificate_id):
    if not re.fullmatch(r"[a-zA-Z0-9]{6,64}", certificate_id or ""):
        return None
    return storage.get_json(record_key(certificate_id))


def save_record(storage, registro):
    storage.put_json(record_key(registro["id"]), registro)
    return registro


def set_revoked(storage, certificate_id, revoked=True, reason=""):
    """
    Anula un certificado sin borrar el archivo. El QR impreso en el papel
    seguirá funcionando, pero la página de verificación dirá que está anulado.
    """
    registro = get_record(storage, certificate_id)
    if not registro:
        return None
    registro["revoked"] = bool(revoked)
    registro["revoked_at"] = datetime.now(timezone.utc).isoformat() if revoked else None
    registro["revoked_reason"] = reason
    return save_record(storage, registro)


def find_record_by_key(storage, key):
    """Registro de un archivo ya subido, o None si no lo tiene."""
    puntero = storage.get_json(pointer_key(key))
    if not puntero:
        return None
    return get_record(storage, puntero.get("id", ""))


def ensure_record(storage, tenant, key, created_at=None):
    """
    Devuelve el registro de un archivo, creándolo si hace falta.

    Los certificados que ya estaban subidos con la versión anterior no tienen
    registro. La primera vez que se pide su QR se les crea uno, así quedan
    verificables sin tener que volver a subirlos.
    """
    registro = find_record_by_key(storage, key)
    if registro:
        return registro

    certificate_id = new_certificate_id()
    registro = {
        "id": certificate_id,
        "tenant": tenant.id,
        "key": key,
        "filename": key.split("/")[-1],
        "folder": "/".join(key.split("/")[:-1]),
        "created_at": (created_at or datetime.now(timezone.utc)).isoformat()
        if not isinstance(created_at, str) else created_at,
        "verification_url": tenant.verification_url(certificate_id),
        "signature": {"signed": False, "reason": "emitido antes de la firma digital"},
        "migrated": True,
        "revoked": False,
    }
    storage.put_json(record_key(certificate_id), registro)
    storage.put_json(pointer_key(key), {"id": certificate_id})
    return registro


def update_key(storage, old_key, new_key):
    """Mantiene el registro al día cuando un certificado cambia de carpeta."""
    registro = find_record_by_key(storage, old_key)
    if not registro:
        return None
    registro["key"] = new_key
    registro["folder"] = "/".join(new_key.split("/")[:-1])
    save_record(storage, registro)
    storage.put_json(pointer_key(new_key), {"id": registro["id"]})
    try:
        storage.delete(pointer_key(old_key))
    except Exception:
        pass
    return registro


def folder_structure(archivos):
    """
    Arma el árbol de carpetas a partir de las claves del bucket.
    Ignora los prefijos internos del sistema.
    """
    carpetas = {}

    for archivo in archivos:
        key = archivo["name"]
        if is_internal(key):
            # La carpeta sí se registra aunque el placeholder no se muestre
            # (pero no si la carpeta misma es interna, como "_entrada")
            if key.endswith(PLACEHOLDER) and not key.split("/", 1)[0].startswith("_"):
                carpeta = "/".join(key.split("/")[:-1])
                carpetas.setdefault(carpeta, {"name": carpeta, "files": []})
            continue

        partes = key.split("/")
        carpeta = "/".join(partes[:-1]) if len(partes) > 1 else "root"
        datos = carpetas.setdefault(carpeta, {"name": carpeta, "files": []})

        copia = dict(archivo)
        copia["filename"] = partes[-1]
        datos["files"].append(copia)

    return carpetas
