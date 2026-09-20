"""
Emite certificados de firma propios (no acreditados) para el Plan Integridad.

Qué es esto y qué NO es
------------------------
Esto genera una autoridad certificadora propia de la plataforma (una sola
vez) y, con ella, un certificado de firma por cada empresa cliente. Permite
firmar certificados PDF sin que la empresa tenga que comprar un certificado
acreditado por INDECOPI (~S/708 al año). El PDF queda protegido igual: si
alguien lo altera después de firmado, cualquier lector de PDF lo detecta.

Lo que NO da es validez legal según la Ley de Firmas y Certificados
Digitales del Perú, porque nuestra autoridad certificadora no está en el
Registro Oficial de Prestadores de Servicios de Certificación (ROPS) de
INDECOPI. Un lector de PDF ajeno (Adobe Reader de un cliente, por ejemplo)
va a marcar la firma como "de un firmante desconocido" hasta que esa persona
instale nuestro certificado raíz en su lista de confianza -algo razonable
para control interno o para un cliente que confía en nosotros, pero no
sustituye una firma acreditada si se necesita validez legal frente a
terceros o una entidad reguladora.

Ver SAAS.md, sección "Firma digital en Perú: costo, requisitos y
alternativas", para la comparación completa con el certificado acreditado.

Uso
---
    # Una sola vez por instalación de la plataforma (guarda los archivos
    # generados en un lugar seguro, fuera del repositorio):
    python scripts/emitir_certificado_propio.py crear-raiz

    # Por cada empresa que quiera el Plan Integridad:
    python scripts/emitir_certificado_propio.py emitir "GEOTOP AQP SAC" --dias 730

El segundo comando imprime el valor listo para pegar en SIGNING_P12_BASE64
de esa empresa, y guarda además el .p12 y el certificado raíz en .pem (para
instalarlo como confiable en Adobe Reader si la empresa lo pide).
"""

import argparse
import base64
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RAIZ_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "certificado_raiz_propio")
RAIZ_KEY = os.path.join(RAIZ_DIR, "raiz.key.pem")
RAIZ_CERT = os.path.join(RAIZ_DIR, "raiz.cert.pem")


def _cargar_raiz():
    from cryptography.hazmat.primitives import serialization
    from cryptography import x509

    if not (os.path.exists(RAIZ_KEY) and os.path.exists(RAIZ_CERT)):
        print(f"No existe una autoridad raíz en {RAIZ_DIR}.")
        print("Primero corre: python scripts/emitir_certificado_propio.py crear-raiz")
        sys.exit(1)

    with open(RAIZ_KEY, "rb") as f:
        clave = serialization.load_pem_private_key(f.read(), password=None)
    with open(RAIZ_CERT, "rb") as f:
        certificado = x509.load_pem_x509_certificate(f.read())
    return clave, certificado


def crear_raiz(nombre_marca="Certinube", dias=3650):
    """
    Genera la autoridad certificadora propia, una sola vez para toda la
    plataforma. La clave privada de este archivo es lo más sensible de todo
    el sistema: quien la tenga puede firmar certificados a nombre de
    cualquier empresa del Plan Integridad. Guárdala fuera del repositorio,
    con copia de respaldo cifrada.
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    if os.path.exists(RAIZ_KEY) or os.path.exists(RAIZ_CERT):
        print(f"Ya existe una autoridad raíz en {RAIZ_DIR}.")
        print("Si la reemplazas, todos los certificados ya emitidos con la anterior")
        print("dejarán de validarse. Bórrala a mano si de verdad quieres una nueva.")
        sys.exit(1)

    os.makedirs(RAIZ_DIR, exist_ok=True)

    clave = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    nombre = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "PE"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, nombre_marca),
        x509.NameAttribute(NameOID.COMMON_NAME, f"{nombre_marca} - Autoridad de Sello de Integridad"),
    ])
    ahora = datetime.datetime.now(datetime.timezone.utc)

    certificado = (
        x509.CertificateBuilder()
        .subject_name(nombre)
        .issuer_name(nombre)
        .public_key(clave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - datetime.timedelta(days=1))
        .not_valid_after(ahora + datetime.timedelta(days=dias))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_cert_sign=True,
                crl_sign=True, key_encipherment=False, data_encipherment=False,
                key_agreement=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .sign(clave, hashes.SHA256())
    )

    with open(RAIZ_KEY, "wb") as f:
        f.write(clave.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
    with open(RAIZ_CERT, "wb") as f:
        f.write(certificado.public_bytes(serialization.Encoding.PEM))

    print(f"Autoridad raíz creada en: {RAIZ_DIR}")
    print()
    print("IMPORTANTE:")
    print(f"  - {RAIZ_KEY} es la clave privada. No la subas a git, no la mandes por")
    print("    correo sin cifrar. Si se filtra, cualquiera puede firmar a nombre de")
    print("    todas las empresas del Plan Integridad.")
    print(f"  - {RAIZ_CERT} es el certificado público. Es el que una empresa instala")
    print("    en Adobe Reader (Editar > Preferencias > Firmas > Identidades y")
    print("    certificados de confianza) si quiere ver sus firmas como válidas.")


def emitir(empresa, dias=365, password=None, carpeta_salida=None):
    """Emite un certificado de firma para una empresa, firmado por la autoridad propia."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    clave_raiz, cert_raiz = _cargar_raiz()

    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "PE"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, empresa),
        x509.NameAttribute(NameOID.COMMON_NAME, f"{empresa} - Sello de Integridad"),
    ])
    ahora = datetime.datetime.now(datetime.timezone.utc)

    certificado = (
        x509.CertificateBuilder()
        .subject_name(nombre)
        .issuer_name(cert_raiz.subject)
        .public_key(clave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - datetime.timedelta(days=1))
        .not_valid_after(ahora + datetime.timedelta(days=dias))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .sign(clave_raiz, hashes.SHA256())
    )

    password = password or base64.urlsafe_b64encode(os.urandom(18)).decode().rstrip("=")
    p12 = pkcs12.serialize_key_and_certificates(
        name=empresa.encode("utf-8"),
        key=clave,
        cert=certificado,
        cas=[cert_raiz],
        encryption_algorithm=serialization.BestAvailableEncryption(password.encode("utf-8")),
    )

    carpeta_salida = carpeta_salida or RAIZ_DIR
    os.makedirs(carpeta_salida, exist_ok=True)
    slug = "".join(c if c.isalnum() else "_" for c in empresa.lower()).strip("_")
    ruta_p12 = os.path.join(carpeta_salida, f"{slug}.p12")
    with open(ruta_p12, "wb") as f:
        f.write(p12)

    print(f"Certificado emitido para: {empresa}")
    print(f"  Válido hasta: {(ahora + datetime.timedelta(days=dias)).date()}")
    print(f"  Archivo .p12 guardado en: {ruta_p12}")
    print(f"  Contraseña del .p12: {password}")
    print()
    print("Variables de entorno para esta empresa:")
    print("  SIGNING_ENABLED=true")
    print(f"  SIGNING_P12_PASSWORD={password}")
    print("  SIGNING_P12_BASE64=<pega el valor de abajo, es una sola línea larga>")
    print()
    print(base64.b64encode(p12).decode("ascii"))
    print()
    print(f"Certificado raíz para instalar en Adobe Reader (opcional): {RAIZ_CERT}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="comando", required=True)

    p_raiz = sub.add_parser("crear-raiz", help="Crea la autoridad certificadora propia (una sola vez)")
    p_raiz.add_argument("--marca", default="Certinube", help="Nombre de la plataforma (por defecto: Certinube)")
    p_raiz.add_argument("--dias", type=int, default=3650, help="Vigencia de la raíz en días (por defecto: 10 años)")

    p_emitir = sub.add_parser("emitir", help="Emite un certificado de firma para una empresa")
    p_emitir.add_argument("empresa", help='Razón social, por ejemplo "GEOTOP AQP SAC"')
    p_emitir.add_argument("--dias", type=int, default=365, help="Vigencia en días (por defecto: 365)")
    p_emitir.add_argument("--password", default=None, help="Contraseña del .p12 (por defecto: se genera una)")
    p_emitir.add_argument("--salida", default=None, help="Carpeta donde guardar el .p12 (por defecto: certificado_raiz_propio/)")

    args = parser.parse_args()

    if args.comando == "crear-raiz":
        crear_raiz(nombre_marca=args.marca, dias=args.dias)
    elif args.comando == "emitir":
        emitir(args.empresa, dias=args.dias, password=args.password, carpeta_salida=args.salida)


if __name__ == "__main__":
    main()
