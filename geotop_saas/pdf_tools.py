"""
Operaciones sobre PDFs, todas en memoria (bytes de entrada, bytes de salida).

La versión anterior guardaba cada PDF en la carpeta uploads/ tres o cuatro
veces por cada subida. Eso impedía desplegar en Vercel, donde el disco es de
solo lectura, y además dejaba archivos sueltos cuando algo fallaba.
"""

from io import BytesIO

import qrcode
from PyPDF2 import PdfReader, PdfWriter
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

# Tamaño de página por defecto si el PDF no declara uno legible
DEFAULT_PAGE_SIZE = letter


def make_qr_png(data, transparent=True, box_size=10, border=0):
    """Genera el PNG del código QR. Devuelve bytes."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)

    image = qr.make_image(fill_color="black", back_color="white").convert("RGBA")

    if transparent:
        # El blanco se vuelve transparente para no tapar el diseño del certificado
        pixels = [
            (255, 255, 255, 0) if pixel[:3] == (255, 255, 255) else pixel
            for pixel in image.getdata()
        ]
        image.putdata(pixels)

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def page_size_of(pdf_bytes):
    """Dimensiones de la primera página, para que el QR no deforme el documento."""
    try:
        reader = PdfReader(BytesIO(pdf_bytes))
        if reader.pages:
            box = reader.pages[0].mediabox
            return (float(box.width), float(box.height))
    except Exception:
        pass
    return DEFAULT_PAGE_SIZE


def qr_overlay(qr_png, page_size, x, y, size):
    """PDF de una sola página con el QR en la posición indicada."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=page_size)
    pdf.drawImage(ImageReader(BytesIO(qr_png)), x, y, size, size, mask="auto")
    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()


def _write(writer):
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class PdfInvalido(ValueError):
    """El archivo recibido no es un PDF que se pueda procesar."""


def _leer(pdf_bytes):
    """Abre el PDF y avisa con un mensaje claro si el archivo no sirve."""
    try:
        return PdfReader(BytesIO(pdf_bytes))
    except Exception as error:
        raise PdfInvalido(
            "El archivo no es un PDF válido o está dañado. "
            "Si viene de un escáner, vuelve a exportarlo como PDF."
        ) from error


def stamp_qr(pdf_bytes, url, qr_config):
    """
    Estampa el QR sobre el PDF y devuelve el resultado.
    qr_config.page decide si va en la primera o en la última página.
    """
    reader = _leer(pdf_bytes)

    qr_png = make_qr_png(url)
    size = page_size_of(pdf_bytes)
    overlay = PdfReader(BytesIO(qr_overlay(qr_png, size, qr_config.x, qr_config.y, qr_config.size)))
    writer = PdfWriter()
    ultima = len(reader.pages) - 1
    objetivo = ultima if qr_config.page == "last" else 0

    for numero, page in enumerate(reader.pages):
        if numero == objetivo:
            page.merge_page(overlay.pages[0])
        writer.add_page(page)

    return _write(writer)


def blank_with_qr(template_bytes, url, qr_config):
    """
    PDF en blanco con el QR en la misma posición que en el certificado.
    Sirve para imprimir el QR sobre un certificado ya emitido en papel.
    """
    return stamp_qr(template_bytes, url, qr_config)


def merge(pdf_list):
    """Une varios PDFs en uno solo. Ignora los que estén dañados."""
    writer = PdfWriter()
    for pdf_bytes in pdf_list:
        try:
            for page in PdfReader(BytesIO(pdf_bytes)).pages:
                writer.add_page(page)
        except Exception:
            continue

    if not writer.pages:
        raise PdfInvalido(
            "No se pudo leer ninguno de los archivos enviados. "
            "Revisa que sean PDFs válidos."
        )

    return _write(writer)


def page_count(pdf_bytes):
    try:
        return len(PdfReader(BytesIO(pdf_bytes)).pages)
    except Exception:
        return 0
