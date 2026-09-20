"""
Panel de plataforma: quien vende el servicio da de alta empresas nuevas
desde una pantalla, sin crear un despliegue a mano.

Vive fuera del mundo de una empresa (no depende de g.tenant), con su propio
login. Si el bucket de control (CONTROL_*) no está configurado, todas las
rutas devuelven un aviso explicando cómo activarlo.
"""

import hmac
import os
from functools import wraps

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from . import control, users
from .billing import FIRMA_ETIQUETAS, PLANS

bp = Blueprint("plataforma", __name__, url_prefix="/plataforma")

SESSION_KEY = "plataforma_user_id"


def _bootstrap_password_matches(password):
    """Contraseña de arranque para crear el primer administrador de la plataforma."""
    secreta = os.getenv("PLATFORM_ADMIN_PASSWORD", "")
    if not secreta:
        return False
    return hmac.compare_digest(secreta, password or "")


def _storage_o_none():
    return control.control_storage()


def current_admin():
    return getattr(g, "plataforma_admin", None)


def _cargar_admin():
    storage = _storage_o_none()
    if storage is None:
        g.plataforma_admin = None
        return
    user_id = session.get(SESSION_KEY)
    g.plataforma_admin = users.get_user(storage, user_id, key=control.ADMINS_KEY) if user_id else None


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        _cargar_admin()
        if g.plataforma_admin is None:
            return redirect(url_for("plataforma.login", siguiente=request.path))
        return view(*args, **kwargs)

    return wrapper


@bp.route("/entrar", methods=["GET", "POST"])
def login():
    storage = _storage_o_none()
    if storage is None:
        return render_template("plataforma/no_configurado.html"), 503

    siguiente = request.args.get("siguiente") or request.form.get("siguiente") or ""
    if not siguiente.startswith("/") or siguiente.startswith("//"):
        siguiente = ""

    hay_admins = users.has_users(storage, key=control.ADMINS_KEY)
    error = None

    if not hay_admins:
        if request.method == "POST":
            if not _bootstrap_password_matches(request.form.get("current_password")):
                error = "La contraseña de arranque (PLATFORM_ADMIN_PASSWORD) no es correcta"
            else:
                try:
                    admin = users.create_user(
                        storage,
                        name=request.form.get("name", ""),
                        email=request.form.get("email", ""),
                        password=request.form.get("password", ""),
                        role="admin",
                        key=control.ADMINS_KEY,
                    )
                except users.UsuarioInvalido as excepcion:
                    error = str(excepcion)
                else:
                    session[SESSION_KEY] = admin["id"]
                    session.permanent = True
                    return redirect(siguiente or url_for("plataforma.panel"))
        return render_template("plataforma/login.html", error=error, siguiente=siguiente, migracion=True)

    if request.method == "POST":
        admin = users.verify_login(storage, request.form.get("email"), request.form.get("password"), key=control.ADMINS_KEY)
        if admin:
            session[SESSION_KEY] = admin["id"]
            session.permanent = True
            users.mark_login(storage, admin["id"], key=control.ADMINS_KEY)
            return redirect(siguiente or url_for("plataforma.panel"))
        error = "Correo o contraseña incorrectos"

    return render_template("plataforma/login.html", error=error, siguiente=siguiente, migracion=False)


@bp.route("/salir")
def logout():
    session.pop(SESSION_KEY, None)
    return redirect(url_for("plataforma.login"))


@bp.get("/")
@login_required
def panel():
    empresas = control.list_tenant_records()
    return render_template("plataforma/panel.html", empresas=empresas, admin=current_admin(), planes=PLANS)


@bp.route("/nueva", methods=["GET", "POST"])
@login_required
def nueva_empresa():
    error = None
    if request.method == "POST":
        datos = {
            "id": request.form.get("id", ""),
            "company_name": request.form.get("company_name", ""),
            "host": request.form.get("host", ""),
            "public_url": request.form.get("public_url", ""),
            "plan": request.form.get("plan", "basico"),
            "primary_color": request.form.get("primary_color", ""),
            "accent_color": request.form.get("accent_color", ""),
            "storage": {
                "bucket": request.form.get("storage_bucket", ""),
                "endpoint": request.form.get("storage_endpoint", ""),
                "region": request.form.get("storage_region", ""),
                "access_key_id": request.form.get("storage_access_key_id", ""),
                "secret_access_key": request.form.get("storage_secret_access_key", ""),
            },
            "admin_name": request.form.get("admin_name", ""),
            "admin_email": request.form.get("admin_email", ""),
            "admin_password": request.form.get("admin_password", ""),
        }
        try:
            tenant, admin = control.create_tenant(datos)
        except control.AltaInvalida as excepcion:
            error = str(excepcion)
        else:
            flash(f"Empresa «{tenant.branding.company_name}» dada de alta. Ya puede entrar {admin['email']}.", "success")
            return redirect(url_for("plataforma.panel"))

    return render_template(
        "plataforma/nueva_empresa.html", error=error, planes=PLANS,
        valores=request.form, firma_etiquetas=FIRMA_ETIQUETAS,
    )


@bp.post("/empresas/<tenant_id>/activar")
@login_required
def activar_empresa(tenant_id):
    control.set_tenant_active(tenant_id, True)
    flash("Empresa reactivada", "success")
    return redirect(url_for("plataforma.panel"))


@bp.post("/empresas/<tenant_id>/desactivar")
@login_required
def desactivar_empresa(tenant_id):
    control.set_tenant_active(tenant_id, False)
    flash("Empresa suspendida: no podrá entrar hasta reactivarla", "success")
    return redirect(url_for("plataforma.panel"))
