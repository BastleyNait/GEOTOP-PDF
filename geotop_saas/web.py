"""Páginas del sistema."""

import base64
import logging
import os
import re
from io import BytesIO

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from PyPDF2 import PdfReader

from . import activity, billing, certificates, pdf_tools, signing, stamps, users
from .auth import admin_required, login_required
from .config import invalidate_tenant_state, save_overrides

logger = logging.getLogger(__name__)

bp = Blueprint("web", __name__)


QR_TEMPLATE_KEY = "_config/plantilla_qr.pdf"
QR_TEMPLATE_MAX_BYTES = 8 * 1024 * 1024


def _plantilla_en_blanco(storage, tenant):
    """
    PDF de fondo para el editor de posición del QR y para el "PDF con QR
    para imprimir encima". Si la empresa subió su propio certificado en
    blanco se usa ese (así el arrastre queda exacto sobre su diseño real);
    si no, se usa la plantilla genérica del sistema.
    """
    try:
        return storage.get_bytes(QR_TEMPLATE_KEY)
    except Exception:
        pass

    ruta = tenant.qr.blank_template
    if not os.path.isabs(ruta):
        ruta = os.path.join(os.path.dirname(os.path.dirname(__file__)), ruta)
    with open(ruta, "rb") as archivo:
        return archivo.read()


@bp.get("/")
@login_required
def index():
    # El consumo solo se consulta cuando el plan tiene límites: un despliegue
    # propio no paga tres lecturas al bucket por cada visita a la portada.
    uso = billing.usage_summary(g.tenant, g.storage) if g.tenant.plan != "manual" else None
    return render_template("index.html", uso=uso)


@bp.get("/archivos")
@bp.get("/archivos/<path:folder>")
@login_required
def files(folder=None):
    carpetas = certificates.folder_structure(g.storage.list_objects())

    if folder and folder not in carpetas:
        abort(404)

    listado = sorted(
        [
            {"name": nombre, "count": len(datos["files"])}
            for nombre, datos in carpetas.items()
            if nombre != "root"
        ],
        key=lambda c: c["name"].lower(),
    )

    return render_template(
        "files.html",
        folders=listado,
        current_path=folder,
        total_files=sum(len(d["files"]) for d in carpetas.values()),
    )


@bp.get("/ajustes")
@login_required
def settings():
    """Muestra cómo está configurada la empresa en este despliegue."""
    tenant = g.tenant
    firma = {"disponible": signing.is_available(), "activada": tenant.signing.enabled}
    if tenant.signing.enabled:
        firma["certificado"] = signing.describe_certificate(tenant.signing)
    uso = billing.usage_summary(tenant, g.storage)
    return render_template(
        "settings.html",
        firma=firma,
        uso=uso,
        stripe_activo=billing.stripe_enabled(),
        planes=billing.PLANS,
        firma_etiquetas=billing.FIRMA_ETIQUETAS,
    )


# ----- usuarios con nombre -----


@bp.get("/usuarios")
@admin_required
def usuarios_lista():
    lista = sorted(users.list_users(g.storage), key=lambda u: u["name"].lower())
    return render_template("usuarios.html", usuarios=lista)


@bp.post("/usuarios")
@admin_required
def usuarios_crear():
    try:
        billing.check_user_limit(g.tenant, g.storage)
        usuario = users.create_user(
            g.storage,
            name=request.form.get("name", ""),
            email=request.form.get("email", ""),
            password=request.form.get("password", ""),
            role=request.form.get("role", "operador"),
        )
    except (users.UsuarioInvalido, billing.LimiteAlcanzado) as error:
        flash(str(error), "error")
    else:
        invalidate_tenant_state(g.tenant.id)
        activity.log(g.storage, "usuario.creado", actor=g.user, target=usuario["email"])
        flash(f"Usuario «{usuario['name']}» creado", "success")
    return redirect(url_for("web.usuarios_lista"))


@bp.post("/usuarios/<user_id>/estado")
@admin_required
def usuarios_estado(user_id):
    activo = request.form.get("active") == "1"
    if user_id == g.user.get("id") and not activo:
        flash("No puedes desactivar tu propia cuenta", "error")
        return redirect(url_for("web.usuarios_lista"))
    usuario = users.set_active(g.storage, user_id, activo)
    if usuario:
        invalidate_tenant_state(g.tenant.id)
        activity.log(g.storage, "usuario.activado" if activo else "usuario.desactivado", actor=g.user, target=usuario["email"])
        flash(f"Usuario «{usuario['name']}» {'activado' if activo else 'desactivado'}", "success")
    return redirect(url_for("web.usuarios_lista"))


@bp.post("/usuarios/<user_id>/rol")
@admin_required
def usuarios_rol(user_id):
    try:
        usuario = users.set_role(g.storage, user_id, request.form.get("role", ""))
    except users.UsuarioInvalido as error:
        flash(str(error), "error")
        return redirect(url_for("web.usuarios_lista"))
    if usuario:
        invalidate_tenant_state(g.tenant.id)
        activity.log(g.storage, "usuario.rol_cambiado", actor=g.user, target=usuario["email"], rol=usuario["role"])
        flash(f"Rol de «{usuario['name']}» actualizado", "success")
    return redirect(url_for("web.usuarios_lista"))


# ----- registro de actividad -----


@bp.get("/actividad")
@admin_required
def actividad():
    eventos = activity.list_recent(g.storage, limit=200)
    return render_template("actividad.html", eventos=eventos)


# ----- ajuste visual del QR -----


def _estampas_con_imagen(storage):
    """Las estampas guardadas, con su imagen embebida en base64 para el editor visual."""
    resultado = []
    for estampa in stamps.list_stamps(storage):
        try:
            contenido = storage.get_bytes(estampa["key"])
        except Exception:
            continue
        b64 = base64.b64encode(contenido).decode("ascii")
        resultado.append({**estampa, "data_url": f"data:{estampa['content_type']};base64,{b64}"})
    return resultado


@bp.get("/ajustes/qr")
@admin_required
def ajustes_qr():
    tiene_plantilla_propia = g.storage.exists(QR_TEMPLATE_KEY)
    return render_template(
        "ajustes_qr.html",
        tiene_plantilla_propia=tiene_plantilla_propia,
        estampas=_estampas_con_imagen(g.storage),
    )


@bp.get("/ajustes/qr/plantilla.pdf")
@admin_required
def ajustes_qr_plantilla():
    """PDF de referencia sobre el que se arrastra el QR en el editor visual."""
    try:
        plantilla = _plantilla_en_blanco(g.storage, g.tenant)
    except OSError:
        abort(404)
    return send_file(BytesIO(plantilla), mimetype="application/pdf")


@bp.post("/ajustes/qr/plantilla")
@admin_required
def ajustes_qr_plantilla_guardar():
    """
    Sube el propio PDF en blanco de la empresa para usarlo como fondo del
    editor de posición del QR (y como base del "PDF con QR para imprimir
    encima"), en vez de la plantilla genérica del sistema.
    """
    if request.form.get("quitar_plantilla") == "1":
        try:
            g.storage.delete(QR_TEMPLATE_KEY)
        except Exception:
            logger.warning("No se pudo borrar la plantilla propia del QR")
        activity.log(g.storage, "ajustes.qr_plantilla_quitada", actor=g.user)
        flash("Se quitó tu plantilla. El editor vuelve a usar la plantilla genérica.", "success")
        return redirect(url_for("web.ajustes_qr"))

    archivo = request.files.get("plantilla")
    if not archivo or not archivo.filename:
        flash("Elige un archivo PDF para usar como plantilla.", "error")
        return redirect(url_for("web.ajustes_qr"))

    if not archivo.filename.lower().endswith(".pdf"):
        flash("La plantilla debe ser un archivo PDF.", "error")
        return redirect(url_for("web.ajustes_qr"))

    contenido = archivo.read(QR_TEMPLATE_MAX_BYTES + 1)
    if len(contenido) > QR_TEMPLATE_MAX_BYTES:
        flash("El PDF no puede pesar más de 8 MB. Prueba con un archivo más liviano.", "error")
        return redirect(url_for("web.ajustes_qr"))

    try:
        # No usar pdf_tools.page_count: traga cualquier error y devuelve 0,
        # así que un archivo que no es un PDF de verdad pasaría igual.
        if len(PdfReader(BytesIO(contenido)).pages) < 1:
            raise ValueError("El PDF no tiene páginas")
    except Exception:
        flash("Ese archivo no se pudo leer como PDF.", "error")
        return redirect(url_for("web.ajustes_qr"))

    g.storage.put_bytes(QR_TEMPLATE_KEY, contenido, content_type="application/pdf")
    activity.log(g.storage, "ajustes.qr_plantilla_actualizada", actor=g.user)
    flash("Plantilla actualizada. Ajusta el QR sobre tu propio certificado.", "success")
    return redirect(url_for("web.ajustes_qr"))


# ----- sellos y firmas manuscritas (capas estampadas junto al QR) -----

ESTAMPA_MAX_BYTES = 2 * 1024 * 1024
ESTAMPA_TIPOS = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


@bp.post("/ajustes/estampas")
@admin_required
def ajustes_estampas_subir():
    """
    Sube una imagen (firma manuscrita, sello de la empresa, etc.) para
    estamparla sobre el certificado junto con el QR, en el mismo paso en el
    que se aplica la firma digital. Evita el ciclo de imprimir, firmar/sellar
    a mano y volver a escanear -que además destruye la firma digital-.
    """
    archivo = request.files.get("estampa")
    if not archivo or not archivo.filename:
        flash("Elige una imagen para el sello o la firma.", "error")
        return redirect(url_for("web.ajustes_qr"))

    extension = archivo.filename.rsplit(".", 1)[-1].lower()
    if extension not in ESTAMPA_TIPOS:
        flash("El sello o la firma debe ser una imagen PNG, JPG o WEBP.", "error")
        return redirect(url_for("web.ajustes_qr"))

    contenido = archivo.read(ESTAMPA_MAX_BYTES + 1)
    if len(contenido) > ESTAMPA_MAX_BYTES:
        flash("La imagen no puede pesar más de 2 MB.", "error")
        return redirect(url_for("web.ajustes_qr"))

    nombre = (request.form.get("nombre") or "").strip() or "Sello o firma"

    try:
        stamps.add_stamp(g.storage, contenido, ESTAMPA_TIPOS[extension], nombre=nombre)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("web.ajustes_qr"))

    activity.log(g.storage, "ajustes.estampa_agregada", actor=g.user, nombre=nombre)
    flash(f'"{nombre}" agregado. Acomódalo sobre el certificado.', "success")
    return redirect(url_for("web.ajustes_qr"))


@bp.post("/ajustes/estampas/<estampa_id>/eliminar")
@admin_required
def ajustes_estampas_eliminar(estampa_id):
    if stamps.delete_stamp(g.storage, estampa_id):
        activity.log(g.storage, "ajustes.estampa_eliminada", actor=g.user, target=estampa_id)
        flash("Sello o firma eliminado.", "success")
    return redirect(url_for("web.ajustes_qr"))


# ----- identidad de la empresa (logo y colores) -----

LOGO_KEY = "_config/logo"
LOGO_MAX_BYTES = 1024 * 1024
LOGO_TIPOS = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "svg": "image/svg+xml",
}
# Un SVG puede traer scripts: se sirve desde nuestro propio dominio, así que
# se rechaza cualquiera que contenga código en vez de solo dibujo.
SVG_PROHIBIDO = (b"<script", b"javascript:", b"<foreignobject", b"onload=", b"onerror=", b"onclick=")


@bp.get("/ajustes/identidad")
@admin_required
def ajustes_identidad():
    return render_template("ajustes_identidad.html")


@bp.post("/ajustes/identidad")
@admin_required
def ajustes_identidad_guardar():
    cambios = {}

    nombre = (request.form.get("company_name") or "").strip()
    if nombre:
        cambios["company_name"] = nombre[:80]

    for campo in ("primary_color", "accent_color"):
        valor = (request.form.get(campo) or "").strip()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", valor):
            cambios[campo] = valor

    if request.form.get("quitar_logo") == "1":
        cambios["logo_url"] = ""
        try:
            g.storage.delete(LOGO_KEY)
        except Exception:
            logger.warning("No se pudo borrar el logo anterior")

    archivo = request.files.get("logo")
    if archivo and archivo.filename:
        extension = archivo.filename.rsplit(".", 1)[-1].lower()
        if extension not in LOGO_TIPOS:
            flash("El logo debe ser un archivo PNG, JPG, WEBP o SVG.", "error")
            return redirect(url_for("web.ajustes_identidad"))

        contenido = archivo.read(LOGO_MAX_BYTES + 1)
        if len(contenido) > LOGO_MAX_BYTES:
            flash("El logo no puede pesar más de 1 MB. Prueba con una imagen más liviana.", "error")
            return redirect(url_for("web.ajustes_identidad"))

        if extension == "svg" and any(marca in contenido.lower() for marca in SVG_PROHIBIDO):
            flash("Ese SVG contiene código y no se puede usar como logo. Expórtalo de nuevo como imagen simple o súbelo en PNG.", "error")
            return redirect(url_for("web.ajustes_identidad"))

        g.storage.put_bytes(LOGO_KEY, contenido, content_type=LOGO_TIPOS[extension])
        cambios["logo_url"] = url_for("web.logo_empresa")
        save_overrides(g.storage, g.tenant.id, {"logo": {"content_type": LOGO_TIPOS[extension]}})

    if cambios:
        save_overrides(g.storage, g.tenant.id, {"branding": cambios})
        activity.log(g.storage, "ajustes.identidad_actualizada", actor=g.user)
        flash("Identidad actualizada", "success")

    return redirect(url_for("web.ajustes_identidad"))


@bp.get("/marca/logo")
def logo_empresa():
    """
    Logo cargado por la empresa. Es público a propósito: aparece en la pantalla
    de acceso y en la página de verificación, que se ven sin iniciar sesión.
    """
    try:
        contenido = g.storage.get_bytes(LOGO_KEY)
    except Exception:
        abort(404)

    tipo = (getattr(g, "tenant_overrides", {}).get("logo") or {}).get("content_type", "image/png")
    respuesta = send_file(BytesIO(contenido), mimetype=tipo, max_age=300)
    # El logo lo sube el cliente: se sirve sin permitir que ejecute nada
    respuesta.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    return respuesta


# ----- verificación pública del QR -----


@bp.get("/v/<certificate_id>")
def verify(certificate_id):
    """
    Página que se abre al escanear el QR. Es pública a propósito: sirve para
    que un cliente compruebe que el certificado que tiene en la mano existe,
    quién lo emitió y si sigue vigente.
    """
    registro = certificates.get_record(g.storage, certificate_id)
    if not registro:
        return render_template("verify.html", record=None), 404

    enlace = g.storage.presign_get(
        registro["key"], expires=3600, download_name=registro.get("filename")
    )
    return render_template("verify.html", record=registro, file_url=enlace)


# ----- descargas -----


@bp.get("/descargar/<path:key>")
@login_required
def download(key):
    if certificates.is_internal(key):
        abort(404)
    return redirect(g.storage.presign_get(key, download_name=key.split("/")[-1]))


@bp.get("/qr/<path:key>")
@login_required
def download_qr(key):
    """PNG del código QR de un certificado."""
    if certificates.is_internal(key):
        abort(404)

    registro = certificates.ensure_record(g.storage, g.tenant, key)
    png = pdf_tools.make_qr_png(registro["verification_url"], transparent=False)

    nombre = key.split("/")[-1].rsplit(".", 1)[0]
    return send_file(
        BytesIO(png),
        mimetype="image/png",
        as_attachment=True,
        download_name=f"qr_{nombre}.png",
    )


@bp.get("/blanco/<path:key>")
@login_required
def download_blank(key):
    """
    PDF en blanco con el QR, para imprimirlo encima de un certificado que ya
    salió en papel sin QR. Es el puente con el proceso anterior.
    """
    if certificates.is_internal(key):
        abort(404)

    registro = certificates.ensure_record(g.storage, g.tenant, key)
    try:
        plantilla = _plantilla_en_blanco(g.storage, g.tenant)
    except OSError:
        logger.exception("No se encontró la plantilla del PDF en blanco")
        abort(500)

    pdf = certificates.blank_with_qr(g.tenant, registro["id"], plantilla)

    nombre = key.split("/")[-1].rsplit(".", 1)[0]
    return send_file(
        BytesIO(pdf),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"qr_{nombre}.pdf",
    )
