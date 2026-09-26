"""
Habilita CORS en el bucket para que el navegador pueda subir los PDFs
directo al almacenamiento, sin pasar por el servidor.

Por qué hace falta:
    El navegador solo permite enviar un archivo a otro dominio si ese dominio
    lo autoriza. Sin esta configuración, la subida directa falla y el sistema
    usa el camino alternativo (el archivo pasa por el servidor), que en Vercel
    está limitado a unos 4.5 MB por archivo.

Cómo se usa:
    python scripts/configurar_cors.py https://certificados.miempresa.com
    python scripts/configurar_cors.py --mostrar     (ver la configuración actual)

Los dominios que no se indiquen quedan fuera, así que conviene pasar todos los
que vayan a usar el sistema (producción y pruebas).

Bucket creado como "público" desde la consola de Backblaze:
    B2 le agrega automáticamente reglas CORS "nativas" (de solo lectura,
    para que cualquiera pueda descargar). La API S3 no permite mezclar sus
    propias reglas con esas, y falla con "InvalidRequest: The bucket
    contains B2 Native CORS rules". En ese caso este script cae solo a la
    API nativa de B2 y agrega ahí la regla de subida, sin tocar las reglas
    de descarga que ya tenía el bucket.
"""

import argparse
import base64
import json
import os
import sys
import urllib.request

from botocore.exceptions import ClientError
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

load_dotenv()

from geotop_saas.config import tenant_from_env  # noqa: E402
from geotop_saas.storage import get_client  # noqa: E402

UPLOAD_RULE_NAME = "certinubeSubidaDirecta"


def reglas(origenes):
    return {
        "CORSRules": [
            {
                "AllowedOrigins": origenes,
                "AllowedMethods": ["PUT", "GET", "HEAD"],
                "AllowedHeaders": ["*"],
                "ExposeHeaders": ["ETag"],
                "MaxAgeSeconds": 3600,
            }
        ]
    }


def _b2_native_llamada(ruta, token, cuerpo, api_url=None):
    base = api_url or "https://api.backblazeb2.com"
    peticion = urllib.request.Request(
        f"{base}/b2api/v2/{ruta}",
        data=json.dumps(cuerpo).encode("utf-8"),
        headers={"Authorization": token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(peticion) as respuesta:
        return json.loads(respuesta.read())


def _b2_native_autorizar(key_id, application_key):
    credenciales = base64.b64encode(f"{key_id}:{application_key}".encode()).decode()
    peticion = urllib.request.Request(
        "https://api.backblazeb2.com/b2api/v2/b2_authorize_account",
        headers={"Authorization": f"Basic {credenciales}"},
    )
    with urllib.request.urlopen(peticion) as respuesta:
        return json.loads(respuesta.read())


def _b2_native_bucket(storage, bucket):
    """Busca el bucket por nombre con la API nativa de B2 (no la S3)."""
    autorizacion = _b2_native_autorizar(storage.access_key_id, storage.secret_access_key)
    datos = _b2_native_llamada(
        "b2_list_buckets",
        autorizacion["authorizationToken"],
        {"accountId": autorizacion["accountId"], "bucketName": bucket},
        api_url=autorizacion["apiUrl"],
    )
    encontrados = datos.get("buckets") or []
    if not encontrados:
        raise RuntimeError(f"La API nativa de B2 no encontró el bucket {bucket}")
    return autorizacion, encontrados[0]


def _cors_nativo_mostrar(storage, bucket):
    _autorizacion, info = _b2_native_bucket(storage, bucket)
    print("(reglas nativas de B2, el bucket no admite CORS por la API S3)")
    print(json.dumps(info.get("corsRules", []), indent=2))


def _cors_nativo_aplicar(storage, bucket, origenes):
    autorizacion, info = _b2_native_bucket(storage, bucket)

    existentes = [r for r in info.get("corsRules", []) if r.get("corsRuleName") != UPLOAD_RULE_NAME]
    nueva_regla = {
        "corsRuleName": UPLOAD_RULE_NAME,
        "allowedOrigins": origenes,
        "allowedOperations": ["s3_put", "s3_get", "s3_head"],
        "allowedHeaders": ["*"],
        "exposeHeaders": ["etag"],
        "maxAgeSeconds": 3600,
    }

    _b2_native_llamada(
        "b2_update_bucket",
        autorizacion["authorizationToken"],
        {
            "accountId": autorizacion["accountId"],
            "bucketId": info["bucketId"],
            "corsRules": existentes + [nueva_regla],
        },
        api_url=autorizacion["apiUrl"],
    )


def main():
    parser = argparse.ArgumentParser(description="Configura CORS en el bucket")
    parser.add_argument("origenes", nargs="*", help="Dominios permitidos, por ejemplo https://certificados.miempresa.com")
    parser.add_argument("--mostrar", action="store_true", help="Solo muestra la configuración actual")
    parser.add_argument("--local", action="store_true", help="Añade http://localhost:8081 para pruebas")
    args = parser.parse_args()

    tenant = tenant_from_env()
    cliente = get_client(tenant.storage)
    bucket = tenant.storage.bucket

    if args.mostrar:
        try:
            actual = cliente.get_bucket_cors(Bucket=bucket)
            print(json.dumps(actual.get("CORSRules", []), indent=2))
        except ClientError as error:
            if "B2 Native CORS rules" in str(error):
                _cors_nativo_mostrar(tenant.storage, bucket)
            else:
                print(f"El bucket {bucket} no tiene reglas CORS configuradas ({error})")
        return 0

    origenes = list(args.origenes)
    if args.local:
        origenes.append("http://localhost:8081")

    if not origenes:
        parser.error("Indica al menos un dominio, o usa --mostrar")

    print(f"Bucket: {bucket}")
    print("Dominios que podrán subir archivos:")
    for origen in origenes:
        print("  -", origen)

    respuesta = input("¿Aplicar esta configuración? (s/n): ").strip().lower()
    if respuesta not in ("s", "si", "sí", "y", "yes"):
        print("Cancelado, no se cambió nada.")
        return 1

    try:
        cliente.put_bucket_cors(Bucket=bucket, CORSConfiguration=reglas(origenes))
    except ClientError as error:
        if "B2 Native CORS rules" not in str(error):
            raise
        print("El bucket ya tiene reglas CORS nativas de B2 (típico de un bucket")
        print("creado como público); se agrega la regla de subida con la API nativa,")
        print("sin tocar las reglas de descarga que ya tenía.")
        _cors_nativo_aplicar(tenant.storage, bucket, origenes)

    print("Listo. La subida directa desde el navegador ya debería funcionar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
