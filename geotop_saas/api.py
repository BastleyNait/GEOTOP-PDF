"""
API JSON del panel.

La subida ocurre en dos pasos, y esa es la diferencia de fondo con la versión
anterior:

    1. POST /api/subidas  -> el servidor devuelve una URL firmada por archivo.
       El navegador sube el PDF directo al bucket. El archivo nunca pasa por
       la aplicación, así que no lo frena el límite de tamaño de las peticiones
       (unos 4.5 MB en Vercel) ni consume memoria del servidor.

    2. POST /api/procesar -> la aplicación lee ese PDF del bucket, le estampa
       el QR, lo firma y lo guarda como certificado.
"""

import logging
import uuid

from flask import Blueprint, g, jsonify, request

from . import activity, billing, certificates, stamps
from .auth import admin_required, login_required
from .storage import safe_key

logger = logging.getLogger(__name__)

bp = Blueprint("api", __name__, url_prefix="/api")

FILES_PER_PAGE = 50
MAX_ARCHIVOS_POR_SUBIDA = 20


def _fecha_local(timestamp_ms, offset_horas=-5):
    """
    Fecha en la zona horaria de la empresa.
    Perú es UTC-5, igual que en la versión anterior.
    """
    from datetime import datetime, timedelta, timezone
    momento = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
    return (momento + timedelta(hours=offset_horas)).strftime("%d/%m/%Y %H:%M:%S")


def _tamano(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{round(size / 1024, 1)} KB"
    return f"{round(size / 1024 / 1024, 1)} MB"


@bp.post("/subidas")
@login_required
def crear_subidas():
    """Devuelve una URL firmada por archivo para subir directo al bucket."""
    datos = request.get_json(silent=True) or {}
    archivos = datos.get("files") or []

    if not archivos:
        return jsonify({"error": "No se indicó ningún archivo"}), 400
    if len(archivos) > MAX_ARCHIVOS_POR_SUBIDA:
        return jsonify({"error": f"Máximo {MAX_ARCHIVOS_POR_SUBIDA} archivos por subida"}), 400

    prefijo = g.tenant.storage.incoming_prefix
    respuesta = []
    for archivo in archivos:
        nombre = safe_key(archivo.get("filename") or "documento.pdf")
        key = f"{prefijo}/{uuid.uuid4().hex}_{nombre}"
        respuesta.append({
            "filename": archivo.get("filename"),
            "key": key,
            "url": g.storage.presign_put(key),
        })

    return jsonify({"uploads": respuesta})


@bp.post("/subir")
@login_required
def subir_por_el_servidor():
    """
    Camino alternativo: el archivo pasa por la aplicación.

    Se usa cuando el bucket todavía no tiene habilitado CORS y el navegador no
    puede subir directo. Funciona bien en un servidor propio; en Vercel solo
    para archivos de menos de 4.5 MB, que es el límite del cuerpo de una
    petición a una función serverless.
    """
    archivos = request.files.getlist("files")
    archivos = [a for a in archivos if a.filename]

    if not archivos:
        return jsonify({"error": "No se recibió ningún archivo"}), 400
    if len(archivos) > MAX_ARCHIVOS_POR_SUBIDA:
        return jsonify({"error": f"Máximo {MAX_ARCHIVOS_POR_SUBIDA} archivos por subida"}), 400

    prefijo = g.tenant.storage.incoming_prefix
    subidos = []
    for archivo in archivos:
        key = f"{prefijo}/{uuid.uuid4().hex}_{safe_key(archivo.filename)}"
        g.storage.put_bytes(key, archivo.read(), content_type="application/pdf")
        subidos.append({"filename": archivo.filename, "key": key})

    return jsonify({"uploads": subidos})


@bp.post("/procesar")
@login_required
def procesar():
    """Lee los PDFs subidos, estampa el QR, firma y guarda el certificado."""
    datos = request.get_json(silent=True) or {}
    keys = datos.get("keys") or []
    nombre = datos.get("filename") or "certificado.pdf"
    carpeta = datos.get("folder") or g.tenant.storage.prefix

    if not keys:
        return jsonify({"error": "No se indicó ningún archivo subido"}), 400

    prefijo = g.tenant.storage.incoming_prefix + "/"
    if any(not key.startswith(prefijo) for key in keys):
        # Sin esta comprobación se podría pedir procesar cualquier archivo del bucket
        return jsonify({"error": "Clave de archivo no válida"}), 400

    try:
        billing.check_certificate_limit(g.tenant, g.storage)
    except billing.LimiteAlcanzado as error:
        return jsonify({"error": str(error)}), 402

    try:
        partes = [g.storage.get_bytes(key) for key in keys]
    except Exception as error:
        logger.exception("No se pudo leer el archivo subido")
        return jsonify({"error": f"No se pudo leer el archivo subido: {error}"}), 400

    try:
        registro = certificates.process(
            g.storage, g.tenant, partes, nombre, carpeta,
            sign=datos.get("sign", True),
        )
    except ValueError as error:
        # Archivo que no es un PDF válido: es culpa de lo que se subió, no del servidor
        return jsonify({"error": str(error)}), 400
    except Exception as error:
        logger.exception("Error al procesar el certificado")
        return jsonify({"error": f"No se pudo procesar el certificado: {error}"}), 500
    finally:
        # El original temporal se borra siempre, haya salido bien o mal
        try:
            g.storage.delete_many(keys)
        except Exception:
            logger.warning("No se pudieron borrar los archivos temporales")

    activity.log(
        g.storage, "certificado.emitido", actor=g.user,
        target=registro["key"], certificate_id=registro["id"], filename=nombre,
    )
    return jsonify({"certificate": registro})


@bp.get("/archivos")
@login_required
def listar_archivos():
    """Listado paginado del explorador."""
    carpeta = (request.args.get("folder") or "").strip()
    busqueda = (request.args.get("q") or "").strip().lower()
    orden = request.args.get("sort", "date")
    direccion = request.args.get("dir", "desc")
    try:
        pagina = max(int(request.args.get("page", 1)), 1)
    except ValueError:
        pagina = 1

    carpetas = certificates.folder_structure(g.storage.list_objects())

    if carpeta:
        datos = carpetas.get(carpeta)
        if datos is None:
            return jsonify({"error": "Carpeta no encontrada"}), 404
        archivos = list(datos["files"])
    else:
        archivos = [a for c in carpetas.values() for a in c["files"]]

    if busqueda:
        archivos = [a for a in archivos if busqueda in a["filename"].lower()]

    invertido = direccion == "desc"
    if orden == "name":
        archivos.sort(key=lambda a: a["filename"].lower(), reverse=invertido)
    else:
        archivos.sort(key=lambda a: a["upload_timestamp"], reverse=invertido)

    total = len(archivos)
    inicio = (pagina - 1) * FILES_PER_PAGE
    pagina_archivos = archivos[inicio:inicio + FILES_PER_PAGE]

    return jsonify({
        "files": [{
            "key": a["name"],
            "filename": a["filename"],
            "folder": "/".join(a["name"].split("/")[:-1]),
            "size": _tamano(a["size"]),
            "date": _fecha_local(a["upload_timestamp"]),
        } for a in pagina_archivos],
        "page": pagina,
        "total": total,
        "has_more": inicio + FILES_PER_PAGE < total,
    })


@bp.get("/carpetas")
@login_required
def listar_carpetas():
    carpetas = certificates.folder_structure(g.storage.list_objects())
    return jsonify({
        "folders": sorted(
            [
                {"name": nombre, "count": len(datos["files"])}
                for nombre, datos in carpetas.items()
                if nombre != "root"
            ],
            key=lambda c: c["name"].lower(),
        ),
        "total": sum(len(d["files"]) for d in carpetas.values()),
    })


@bp.post("/carpetas")
@login_required
def crear_carpeta():
    datos = request.get_json(silent=True) or request.form
    nombre = (datos.get("folder_name") or "").strip()
    padre = (datos.get("parent_folder") or "").strip()

    if not nombre:
        return jsonify({"error": "El nombre de la carpeta no puede estar vacío"}), 400

    ruta = safe_key(f"{padre}/{nombre}" if padre and padre != "root" else nombre)
    marcador = f"{ruta}/{certificates.PLACEHOLDER}"

    if g.storage.exists(marcador):
        return jsonify({"error": "La carpeta ya existe"}), 400

    g.storage.put_bytes(marcador, b"", content_type="text/plain")
    return jsonify({"folder": ruta})


@bp.post("/carpetas/eliminar")
@login_required
def eliminar_carpeta():
    datos = request.get_json(silent=True) or request.form
    carpeta = (datos.get("folder") or "").strip().strip("/")

    if not carpeta:
        return jsonify({"error": "No se indicó la carpeta"}), 400

    claves = [a["name"] for a in g.storage.list_objects(prefix=f"{carpeta}/")]
    if not claves:
        return jsonify({"error": "La carpeta no existe o está vacía"}), 404

    g.storage.delete_many(claves)
    g.storage.invalidate()
    return jsonify({"deleted": len(claves)})


@bp.post("/mover")
@login_required
def mover_archivo():
    datos = request.get_json(silent=True) or request.form
    origen = (datos.get("old_path") or "").strip()
    destino = (datos.get("new_folder") or "").strip().strip("/")

    if not origen:
        return jsonify({"error": "No se indicó el archivo"}), 400

    nombre = origen.split("/")[-1]
    nuevo = f"{destino}/{nombre}" if destino and destino != "root" else nombre

    if nuevo == origen:
        return jsonify({"key": nuevo})

    g.storage.move(origen, nuevo)
    certificates.update_key(g.storage, origen, nuevo)
    return jsonify({"key": nuevo})


@bp.post("/eliminar")
@login_required
def eliminar_archivo():
    datos = request.get_json(silent=True) or request.form
    key = (datos.get("key") or "").strip()

    if not key or certificates.is_internal(key):
        return jsonify({"error": "Archivo no válido"}), 400

    g.storage.delete(key)
    activity.log(g.storage, "certificado.eliminado", actor=g.user, target=key)
    return jsonify({"deleted": key})


@bp.post("/certificados/<certificate_id>/anular")
@admin_required
def anular(certificate_id):
    """
    Anula un certificado. El papel ya impreso sigue teniendo su QR, pero al
    escanearlo la página de verificación avisará que fue anulado.
    """
    datos = request.get_json(silent=True) or {}
    anulado = bool(datos.get("revoked", True))
    registro = certificates.set_revoked(
        g.storage, certificate_id,
        revoked=anulado,
        reason=datos.get("reason", ""),
    )
    if not registro:
        return jsonify({"error": "Certificado no encontrado"}), 404
    activity.log(
        g.storage, "certificado.anulado" if anulado else "certificado.reactivado",
        actor=g.user, target=registro["key"], certificate_id=certificate_id,
        reason=datos.get("reason", ""),
    )
    return jsonify({"certificate": registro})


# ----- ajuste visual del QR -----


def _guarda_overrides(cambios):
    """Combina 'cambios' con los overrides ya guardados y los persiste."""
    from .config import save_overrides

    return save_overrides(g.storage, g.tenant.id, cambios)


@bp.post("/ajustes/qr")
@admin_required
def guardar_qr():
    """
    Guarda la posición y el tamaño del QR ajustados desde el editor visual.
    Coordenadas en puntos PDF (origen abajo a la izquierda), calculadas por
    el navegador a partir de dónde se soltó el QR sobre la vista previa.
    """
    datos = request.get_json(silent=True) or {}
    try:
        x = float(datos.get("x"))
        y = float(datos.get("y"))
        size = float(datos.get("size"))
    except (TypeError, ValueError):
        return jsonify({"error": "Posición no válida"}), 400

    pagina = datos.get("page") if datos.get("page") in ("first", "last") else "first"
    if size <= 0 or size > 400:
        return jsonify({"error": "El tamaño del QR no es válido"}), 400

    overrides = _guarda_overrides({"qr": {"x": round(x, 1), "y": round(y, 1), "size": round(size, 1), "page": pagina}})
    activity.log(g.storage, "ajustes.qr_actualizado", actor=g.user, qr=overrides["qr"])
    return jsonify({"qr": overrides["qr"]})


# ----- sellos y firmas manuscritas -----


@bp.post("/ajustes/estampas/<estampa_id>")
@admin_required
def actualizar_estampa(estampa_id):
    """Guarda posición, tamaño y página de un sello o firma, ajustados en el editor visual."""
    datos = request.get_json(silent=True) or {}
    try:
        x = float(datos.get("x"))
        y = float(datos.get("y"))
        width = float(datos.get("width"))
        height = float(datos.get("height"))
    except (TypeError, ValueError):
        return jsonify({"error": "Posición no válida"}), 400

    if width <= 0 or width > 800 or height <= 0 or height > 800:
        return jsonify({"error": "El tamaño no es válido"}), 400

    pagina = datos.get("page") if datos.get("page") in ("first", "last") else "first"

    estampa = stamps.update_stamp(g.storage, estampa_id, {
        "x": round(x, 1), "y": round(y, 1),
        "width": round(width, 1), "height": round(height, 1),
        "page": pagina,
    })
    if not estampa:
        return jsonify({"error": "No se encontró ese sello o firma"}), 404

    activity.log(g.storage, "ajustes.estampa_actualizada", actor=g.user, target=estampa_id)
    return jsonify({"estampa": estampa})


@bp.post("/ajustes/estampas/reordenar")
@admin_required
def reordenar_estampas():
    """Cambia el orden de las capas: el primer id de la lista queda debajo."""
    datos = request.get_json(silent=True) or {}
    ids = datos.get("order") or []
    if not isinstance(ids, list) or not ids:
        return jsonify({"error": "Orden no válido"}), 400

    nuevas = stamps.reorder(g.storage, ids)
    return jsonify({"order": [e["id"] for e in nuevas]})


# ----- facturación -----


@bp.post("/facturacion/checkout")
@admin_required
def facturacion_checkout():
    if g.tenant.plan == "manual":
        return jsonify({"error": "Este despliegue no usa planes de suscripción"}), 400

    datos = request.get_json(silent=True) or {}
    plan_id = datos.get("plan")
    base = g.tenant.public_url.rstrip("/") if g.tenant.public_url else request.url_root.rstrip("/")

    try:
        sesion = billing.create_checkout_session(
            g.tenant, plan_id,
            success_url=f"{base}/ajustes?facturacion=ok",
            cancel_url=f"{base}/ajustes?facturacion=cancelado",
            customer_email=g.user.get("email") if g.user else None,
        )
    except (billing.LimiteAlcanzado, RuntimeError, ValueError) as error:
        return jsonify({"error": str(error)}), 400

    return jsonify({"url": sesion.url})


@bp.post("/facturacion/portal")
@admin_required
def facturacion_portal():
    base = g.tenant.public_url.rstrip("/") if g.tenant.public_url else request.url_root.rstrip("/")
    try:
        sesion = billing.create_billing_portal_session(g.tenant, g.storage, return_url=f"{base}/ajustes")
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"url": sesion.url})
