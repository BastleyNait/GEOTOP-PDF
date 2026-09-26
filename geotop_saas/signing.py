"""
Firma digital de PDFs (PAdES), en memoria.

Qué cambia para la empresa:

    Antes: imprimir el certificado, firmarlo a mano, sellarlo, escanearlo,
    subirlo, y volver a imprimir el QR encima del papel. Tres pasadas.

    Ahora: el certificado se firma digitalmente y se le estampa el QR en el
    mismo paso. Si hace falta una copia en papel, se imprime una sola vez,
    ya con la firma y el QR.

La firma queda dentro del PDF, así que cualquier lector de PDF avisa si el
documento fue alterado después de firmarlo. La página de verificación con el
QR cumple otra función: confirma que ese certificado existe y está vigente.

El certificado .p12 de la empresa nunca se guarda en el repositorio ni en
disco: llega en base64 por variable de entorno y se carga en memoria.
"""

import base64
import logging
from io import BytesIO

logger = logging.getLogger(__name__)


class SigningUnavailable(RuntimeError):
    """La firma digital no está disponible o no está bien configurada."""


def is_available():
    """Indica si las librerías de firma están instaladas en este entorno."""
    try:
        import pyhanko  # noqa: F401
        return True
    except ImportError:
        return False


def _load_signer(config):
    """
    Construye el firmante a partir del .p12 en base64, sin tocar el disco.

    pyhanko trabaja con objetos asn1crypto, así que se convierte lo que
    devuelve cryptography al cargar el archivo .p12.
    """
    try:
        from asn1crypto import keys as asn1_keys
        from asn1crypto import x509 as asn1_x509
        from cryptography.hazmat.primitives.serialization import (
            Encoding,
            NoEncryption,
            PrivateFormat,
            pkcs12,
        )
        from pyhanko.sign import signers
        from pyhanko_certvalidator.registry import SimpleCertificateStore
    except ImportError as error:
        raise SigningUnavailable(
            "Faltan las librerías de firma digital. Instala: pip install pyhanko"
        ) from error

    if not config.p12_base64:
        raise SigningUnavailable("No se configuró el certificado de firma (.p12)")

    try:
        p12_bytes = base64.b64decode(config.p12_base64)
    except Exception as error:
        raise SigningUnavailable("El certificado .p12 en base64 no es válido") from error

    password = config.p12_password.encode("utf-8") if config.p12_password else None

    try:
        private_key, certificate, extra_certs = pkcs12.load_key_and_certificates(
            p12_bytes, password
        )
    except Exception as error:
        raise SigningUnavailable(
            "No se pudo abrir el certificado .p12: revisa la contraseña"
        ) from error

    if private_key is None or certificate is None:
        raise SigningUnavailable("El archivo .p12 no contiene clave privada y certificado")

    signing_cert = asn1_x509.Certificate.load(certificate.public_bytes(Encoding.DER))
    signing_key = asn1_keys.PrivateKeyInfo.load(
        private_key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    )

    # Los certificados intermedios de la cadena hacen que la firma se pueda
    # validar sin tener que instalar nada en la computadora de quien la revisa.
    registry = SimpleCertificateStore()
    cadena = [asn1_x509.Certificate.load(c.public_bytes(Encoding.DER)) for c in (extra_certs or [])]
    registry.register_multiple(cadena)

    return signers.SimpleSigner(
        signing_cert=signing_cert,
        signing_key=signing_key,
        cert_registry=registry,
    )


def sign_pdf(pdf_bytes, config, field_name="Firma"):
    """
    Devuelve el PDF firmado. Si la firma no está configurada, levanta
    SigningUnavailable para que quien llama decida si continuar sin firma.
    """
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import signers
    from pyhanko.sign.fields import SigFieldSpec, SigSeedSubFilter

    signer = _load_signer(config)

    timestamper = None
    if config.timestamp_url:
        from pyhanko.sign.timestamps import HTTPTimeStamper
        timestamper = HTTPTimeStamper(url=config.timestamp_url)

    writer = IncrementalPdfFileWriter(BytesIO(pdf_bytes))

    # Firma visible: un recuadro sobre la primera página. Es opcional, porque
    # muchas empresas prefieren que no altere el diseño del certificado.
    if config.visible:
        from pyhanko.sign.fields import append_signature_field
        append_signature_field(
            writer,
            SigFieldSpec(
                sig_field_name=field_name,
                on_page=0,
                box=(
                    config.visible_x,
                    config.visible_y,
                    config.visible_x + config.visible_width,
                    config.visible_y + config.visible_height,
                ),
            ),
        )

    metadata = signers.PdfSignatureMetadata(
        field_name=field_name,
        reason=config.reason or None,
        location=config.location or None,
        # PAdES es el perfil de firma que piden las normas europeas y el que
        # usan las entidades de certificación en Latinoamérica.
        subfilter=SigSeedSubFilter.PADES,
        # embed_validation_info exige pasar ademas un validation_context (para
        # buscar OCSP/CRL de la cadena) que este sistema no construye; iba
        # atado a bool(timestamper) por error y rompia toda firma en cuanto se
        # configuraba SIGNING_TIMESTAMP_URL.
        embed_validation_info=False,
        use_pades_lta=False,
    )

    salida = BytesIO()
    signers.sign_pdf(
        writer,
        metadata,
        signer=signer,
        timestamper=timestamper,
        output=salida,
        existing_fields_only=config.visible,
    )
    return salida.getvalue()


def sign_if_enabled(pdf_bytes, config):
    """
    Firma el PDF si la empresa tiene la firma activada.
    Devuelve (pdf, info) donde info describe qué pasó, para guardarlo en el
    registro del certificado y mostrarlo en la página de verificación.
    """
    if not config.enabled:
        return pdf_bytes, {"signed": False, "reason": "firma digital no activada"}

    try:
        firmado = sign_pdf(pdf_bytes, config)
        return firmado, {
            "signed": True,
            "timestamped": bool(config.timestamp_url),
            "subject": describe_certificate(config).get("subject", ""),
        }
    except SigningUnavailable as error:
        # Una empresa sin firma configurada debe poder seguir usando el sistema.
        logger.warning("No se firmó el documento: %s", error)
        return pdf_bytes, {"signed": False, "reason": str(error)}
    except Exception as error:
        logger.exception("Error al firmar el documento")
        return pdf_bytes, {"signed": False, "reason": f"error al firmar: {error}"}


def describe_certificate(config):
    """Datos del certificado de firma, para mostrarlos en la configuración."""
    try:
        signer = _load_signer(config)
        cert = signer.signing_cert
        return {
            "subject": cert.subject.human_friendly,
            "issuer": cert.issuer.human_friendly,
            "valid_from": cert["tbs_certificate"]["validity"]["not_before"].native.isoformat(),
            "valid_until": cert["tbs_certificate"]["validity"]["not_after"].native.isoformat(),
            "serial": str(cert.serial_number),
        }
    except SigningUnavailable as error:
        return {"error": str(error)}
    except Exception as error:  # pragma: no cover - depende del archivo del cliente
        return {"error": str(error)}
