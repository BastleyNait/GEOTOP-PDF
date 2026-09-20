"""
Acceso al panel con usuarios con nombre.

La versión anterior tenía una sola contraseña por empresa: cualquiera que la
supiera podía subir, mover o eliminar certificados, y no quedaba forma de
saber quién hizo qué. Ahora cada persona entra con su nombre y correo, lo que
permite saber quién emitió cada certificado (necesario para venderlo) y
alimenta el registro de actividad.

Migración automática: una empresa que ya tenía ADMIN_PASSWORD/ADMIN_PASSWORD_HASH
y todavía no cargó ningún usuario ve, en vez del login normal, una pantalla
para crear su primera cuenta de administrador usando esa contraseña como
llave de una sola vez. Desde ahí en adelante se entra con nombre y correo.

La página de verificación del QR queda pública a propósito: la idea es que
cualquiera pueda comprobar un certificado sin tener cuenta.
"""

import hmac
from functools import wraps

from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for

from . import activity, users
from .config import invalidate_tenant_state

bp = Blueprint("auth", __name__)

TENANT_SESSION_KEY = "tenant_id"
USER_SESSION_KEY = "user_id"


def password_matches(auth_config, password):
    if auth_config.password_hash:
        from werkzeug.security import check_password_hash
        return check_password_hash(auth_config.password_hash, password or "")
    if auth_config.password:
        # compare_digest evita filtrar la contraseña por el tiempo de respuesta
        return hmac.compare_digest(auth_config.password, password or "")
    return False


def auth_required(tenant):
    """Si la empresa exige iniciar sesión: tiene contraseña heredada o ya tiene usuarios."""
    return tenant.auth.enabled or g.get("tenant_has_users", False)


def is_logged_in():
    tenant = g.tenant
    if not auth_required(tenant):
        return True
    return session.get(USER_SESSION_KEY) is not None and session.get(TENANT_SESSION_KEY) == tenant.id


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            if request.path.startswith("/api/"):
                return {"error": "Necesitas iniciar sesión"}, 401
            return redirect(url_for("auth.login", siguiente=request.path))
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    """Como login_required, pero además exige rol de administrador (si hay usuarios con roles)."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            if request.path.startswith("/api/"):
                return {"error": "Necesitas iniciar sesión"}, 401
            return redirect(url_for("auth.login", siguiente=request.path))
        if g.user is not None and g.user.get("role") != "admin":
            if request.path.startswith("/api/"):
                return {"error": "Necesitas permisos de administrador"}, 403
            abort(403)
        return view(*args, **kwargs)

    return wrapper


def _iniciar_sesion(tenant, usuario):
    session[TENANT_SESSION_KEY] = tenant.id
    session[USER_SESSION_KEY] = usuario["id"]
    session.permanent = True
    g.user = usuario


def _siguiente_seguro():
    siguiente = request.args.get("siguiente") or request.form.get("siguiente") or ""
    # Solo se acepta una ruta interna, para que nadie use el login como trampolín hacia otro sitio
    if not siguiente.startswith("/") or siguiente.startswith("//"):
        siguiente = ""
    return siguiente


@bp.route("/entrar", methods=["GET", "POST"])
def login():
    tenant = g.tenant
    storage = g.storage
    siguiente = _siguiente_seguro()

    if not auth_required(tenant):
        return redirect(url_for("web.index"))

    if not g.tenant_has_users:
        return _crear_primer_administrador(tenant, storage, siguiente)

    error = None
    if request.method == "POST":
        usuario = users.verify_login(storage, request.form.get("email"), request.form.get("password"))
        if usuario:
            _iniciar_sesion(tenant, usuario)
            users.mark_login(storage, usuario["id"])
            activity.log(storage, "sesion.inicio", actor=usuario)
            return redirect(siguiente or url_for("web.index"))
        error = "Correo o contraseña incorrectos"

    return render_template("login.html", error=error, siguiente=siguiente, migracion=False)


def _crear_primer_administrador(tenant, storage, siguiente):
    """
    Empresa que ya tenía contraseña única y todavía no tiene usuarios con
    nombre: crea la primera cuenta de administrador usando esa contraseña
    como llave de una sola vez.
    """
    error = None
    if request.method == "POST":
        if not password_matches(tenant.auth, request.form.get("current_password")):
            error = "La contraseña actual no es correcta"
        else:
            try:
                usuario = users.create_user(
                    storage,
                    name=request.form.get("name", ""),
                    email=request.form.get("email", ""),
                    password=request.form.get("password", ""),
                    role="admin",
                )
            except users.UsuarioInvalido as excepcion:
                error = str(excepcion)
            else:
                invalidate_tenant_state(tenant.id)
                g.tenant_has_users = True
                _iniciar_sesion(tenant, usuario)
                activity.log(storage, "sesion.inicio", actor=usuario, detalle="primera cuenta creada")
                return redirect(siguiente or url_for("web.index"))

    return render_template("login.html", error=error, siguiente=siguiente, migracion=True)


@bp.route("/salir")
def logout():
    if g.user:
        activity.log(g.storage, "sesion.cierre", actor=g.user)
    session.pop(USER_SESSION_KEY, None)
    return redirect(url_for("auth.login"))
