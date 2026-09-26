"""
Sitio público de Certinube: la página que se manda a los prospectos.

No pertenece a ninguna empresa. Se sirve siempre en /producto y, además, en
la raíz de los dominios listados en PLATFORM_SITE_HOSTS (por ejemplo
"certinube.com,www.certinube.com"). /producto/ejemplo es una verificación de
muestra con datos ficticios, para que el QR de la página se pueda escanear
de verdad desde un celular.
"""

import os
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from urllib.parse import quote

import qrcode
import qrcode.image.svg
from flask import Blueprint, render_template, request, url_for

from .config import platform_brand

bp = Blueprint("sitio", __name__)

PREFIJO = "/producto"


def hosts_del_sitio():
    return {h.strip().lower() for h in os.getenv("PLATFORM_SITE_HOSTS", "").split(",") if h.strip()}


def es_host_del_sitio(host):
    return host.split(":")[0].lower() in hosts_del_sitio()


def _whatsapp():
    numero = os.getenv("PLATFORM_WHATSAPP", "51987545926").strip().lstrip("+")
    texto = "Hola, quisiera una demostración de Certinube para mi empresa."
    return {
        "numero": numero,
        "legible": "+" + numero[:2] + " " + numero[2:5] + " " + numero[5:8] + " " + numero[8:],
        "enlace": f"https://wa.me/{numero}?text={quote(texto)}",
    }


def _qr_svg(datos):
    """QR como SVG en línea (vectorial, nítido a cualquier escala)."""
    imagen = qrcode.make(datos, image_factory=qrcode.image.svg.SvgPathImage, border=0, box_size=10)
    buffer = BytesIO()
    imagen.save(buffer)
    svg = buffer.getvalue().decode("utf-8")
    return svg[svg.index("<svg"):]


def landing():
    enlace_ejemplo = request.url_root.rstrip("/") + url_for("sitio.ejemplo")
    return render_template(
        "sitio/landing.html",
        marca=platform_brand(),
        whatsapp=_whatsapp(),
        qr_ejemplo=_qr_svg(enlace_ejemplo),
        enlace_ejemplo=enlace_ejemplo,
    )


@bp.get(PREFIJO)
def producto():
    return landing()


@bp.get(PREFIJO + "/ejemplo")
def ejemplo():
    """Página de verificación real, con un certificado ficticio."""
    branding = SimpleNamespace(
        company_name="Laboratorio Demo",
        logo_url="",
        primary_color="#E0A82E",
        accent_color="#1F4E8C",
    )
    registro = {
        "id": "ae4970d9753d",
        "filename": "Certificado de calibración CAL-2026-00123.pdf",
        "created_at": datetime(2026, 9, 15, 16, 40, tzinfo=timezone.utc).isoformat(),
        "revoked": False,
        "sha256": "7ff2e8d496d8f87f7f333a8b1864d601ce77d9c83107bbb91768e37aa95aa60b",
        "signature": {
            "signed": True,
            "timestamped": True,
            "subject": "Laboratorio Demo SAC · Sello de Integridad · PE",
        },
    }
    return render_template(
        "verify.html",
        record=registro,
        file_url=None,
        branding=branding,
        tenant=None,
        marca=platform_brand(),
        es_ejemplo=True,
        enlace_sitio=url_for("sitio.producto"),
    )
