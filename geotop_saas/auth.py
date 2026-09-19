"""
Acceso al panel con una contraseña por empresa.

La versión anterior no tenía ningún control: cualquiera que conociera la
dirección podía subir, mover o eliminar certificados. Para vender esto como
servicio hace falta, como mínimo, una puerta.

La página de verificación del QR queda pública a propósito: la idea es que
cualquiera pueda comprobar un certificado sin tener cuenta.
"""

import hmac
from functools import wraps

from flask import Blueprint, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

bp = Blueprint("auth", __name__)

SESSION_KEY = "autenticado_en"


def password_matches(auth_config, password):
    if auth_config.password_hash:
        return check_password_hash(auth_config.password_hash, password or "")
    if auth_config.password:
        # compare_digest evita filtrar la contraseña por el tiempo de respuesta
        return hmac.compare_digest(auth_config.password, password or "")
    return False


def is_logged_in():
    tenant = g.tenant
    if not tenant.auth.enabled:
        return True
    return session.get(SESSION_KEY) == tenant.id


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            if request.path.startswith("/api/"):
                return {"error": "Necesitas iniciar sesión"}, 401
            return redirect(url_for("auth.login", siguiente=request.path))
        return view(*args, **kwargs)

    return wrapper


@bp.route("/entrar", methods=["GET", "POST"])
def login():
    tenant = g.tenant

    if not tenant.auth.enabled:
        return redirect(url_for("web.index"))

    error = None
    siguiente = request.args.get("siguiente") or request.form.get("siguiente") or ""
    # Solo se acepta una ruta interna, para que nadie use el login como
    # trampolín hacia otro sitio
    if not siguiente.startswith("/") or siguiente.startswith("//"):
        siguiente = ""

    if request.method == "POST":
        if password_matches(tenant.auth, request.form.get("password")):
            session[SESSION_KEY] = tenant.id
            session.permanent = True
            return redirect(siguiente or url_for("web.index"))
        error = "Contraseña incorrecta"

    return render_template("login.html", error=error, siguiente=siguiente)


@bp.route("/salir")
def logout():
    session.pop(SESSION_KEY, None)
    return redirect(url_for("auth.login"))
