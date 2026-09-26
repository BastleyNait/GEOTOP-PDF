"""
Sellos y firmas manuscritas estampadas sobre el certificado.

Además del QR y de la firma digital, muchas empresas necesitan que el
documento final se vea con la firma a mano de quien lo emite y el sello de
la empresa -el mismo patrón que un papel firmado y sellado a mano-. Antes,
la única forma de lograr eso era imprimir, firmar/sellar a mano y volver a
escanear, lo que además destruye la firma digital (ver signing.py: la firma
vive en bytes concretos del archivo, no en el dibujo de la página, así que
reimprimir un PDF ya firmado deja un documento sin ninguna firma real).

Esta capa evita ese problema: la empresa sube las imágenes una sola vez y el
sistema las estampa junto con el QR, en el mismo paso en el que después se
aplica la firma digital.

Se pueden subir varias (firma, sello, lo que haga falta) y acomodarlas en
capas: el orden de la lista es el orden en el que se dibujan, así que la
última queda encima de las anteriores.
"""

import uuid
from datetime import datetime, timezone

INDEX_KEY = "_config/estampas/index.json"
IMAGE_PREFIX = "_config/estampas"

MAX_ESTAMPAS = 8

TIPOS_PERMITIDOS = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}

CAMPOS_POSICION = ("x", "y", "width", "height", "page")


def _now():
    return datetime.now(timezone.utc).isoformat()


def list_stamps(storage):
    """Las estampas en orden de capa: la primera queda debajo, la última encima."""
    return storage.get_json(INDEX_KEY) or []


def _save(storage, estampas):
    storage.put_json(INDEX_KEY, estampas)
    return estampas


def add_stamp(storage, content, content_type, nombre=""):
    estampas = list_stamps(storage)
    if len(estampas) >= MAX_ESTAMPAS:
        raise ValueError(f"Ya hay {MAX_ESTAMPAS} sellos/firmas cargados, el máximo permitido")

    extension = {v: k for k, v in TIPOS_PERMITIDOS.items()}.get(content_type, "png")
    stamp_id = uuid.uuid4().hex[:12]
    key = f"{IMAGE_PREFIX}/{stamp_id}.{extension}"
    storage.put_bytes(key, content, content_type=content_type)

    estampa = {
        "id": stamp_id,
        "key": key,
        "content_type": content_type,
        "nombre": (nombre or "Sello").strip()[:60],
        "x": 60.0,
        "y": 60.0,
        "width": 140.0,
        "height": 70.0,
        "page": "first",
        "created_at": _now(),
    }
    estampas.append(estampa)
    _save(storage, estampas)
    return estampa


def update_stamp(storage, stamp_id, cambios):
    """Actualiza solo los campos de posición conocidos; ignora el resto."""
    estampas = list_stamps(storage)
    for estampa in estampas:
        if estampa["id"] == stamp_id:
            for campo in CAMPOS_POSICION:
                if campo in cambios:
                    estampa[campo] = cambios[campo]
            _save(storage, estampas)
            return estampa
    return None


def delete_stamp(storage, stamp_id):
    estampas = list_stamps(storage)
    borrada = next((e for e in estampas if e["id"] == stamp_id), None)
    if not borrada:
        return False

    restantes = [e for e in estampas if e["id"] != stamp_id]
    try:
        storage.delete(borrada["key"])
    except Exception:
        pass
    _save(storage, restantes)
    return True


def reorder(storage, ids_en_orden):
    """Cambia el orden de las capas: el primer id de la lista queda debajo."""
    por_id = {e["id"]: e for e in list_stamps(storage)}
    nuevas = [por_id[i] for i in ids_en_orden if i in por_id]
    # una estampa que no vino en la lista (por ejemplo, se subió en otra
    # pestaña justo antes) se agrega al final en vez de perderse
    faltantes = [e for e in por_id.values() if e["id"] not in ids_en_orden]
    return _save(storage, nuevas + faltantes)
