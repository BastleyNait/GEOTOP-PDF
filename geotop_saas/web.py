"""Páginas del sistema."""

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

from . import activity, billing, certificates, pdf_tools, signing, users
from .auth import admin_required, login_required
from .config import invalidate_tenant_state, save_overrides

logger = logging.getLogger(__name__)

bp = Blueprint("web", __name__)


def _plantilla_en_blanco(tenant):
    """Lee la plantilla del PDF en blanco. Solo lectura: funciona en serverless."""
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


@bp.get("/ajustes/qr")
@admin_required
def ajustes_qr():
    return render_template("ajustes_qr.html")


@bp.get("/ajustes/qr/plantilla.pdf")
@admin_required
def ajustes_qr_plantilla():
    """PDF de referencia sobre el que se arrastra el QR en el editor visual."""
    try:
        plantilla = _plantilla_en_blanco(g.tenant)
    except OSError:
        abort(404)
    return send_file(BytesIO(plantilla), mimetype="application/pdf")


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
        plantilla = _plantilla_en_blanco(g.tenant)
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
