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
"""

import argparse
import json
import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

load_dotenv()

from geotop_saas.config import tenant_from_env  # noqa: E402
from geotop_saas.storage import get_client  # noqa: E402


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
        except Exception as error:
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

    cliente.put_bucket_cors(Bucket=bucket, CORSConfiguration=reglas(origenes))
    print("Listo. La subida directa desde el navegador ya debería funcionar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
