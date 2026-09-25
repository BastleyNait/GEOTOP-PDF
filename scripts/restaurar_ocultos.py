"""
Restaura archivos ocultos ("eliminados") en Backblaze B2, con vista previa.

Cuando la aplicación elimina un archivo, Backblaze no lo destruye: le pone una
marca de "oculto" encima y la versión anterior sigue guardada. Quitar esa marca
lo devuelve a la vista. Este script lista lo que está oculto y, solo si se lo
pides, quita las marcas.

Por defecto NO cambia nada: muestra qué restauraría.

Ejemplos (desde la carpeta del proyecto, con el .env de siempre):

    # Ver todo lo que está oculto hoy
    python scripts/restaurar_ocultos.py

    # Solo lo ocultado el 24 y 25 de septiembre
    python scripts/restaurar_ocultos.py --desde 2026-09-24 --hasta 2026-09-25

    # Solo una carpeta
    python scripts/restaurar_ocultos.py --carpeta ESTACIONES_TOTALES

    # Restaurar de verdad lo que muestra el filtro (pide escribir RESTAURAR)
    python scripts/restaurar_ocultos.py --desde 2026-09-24 --hasta 2026-09-25 --aplicar

Las horas se leen en hora de Perú (UTC-5). Los archivos internos del sistema
(los que empiezan con guion bajo) se ignoran salvo que se pida --incluir-internos.
No se restaura nada que no tenga una versión anterior guardada.
"""
import argparse
import collections
import os
import sys
from datetime import datetime, timedelta, timezone

import boto3
from botocore.client import Config
from dotenv import load_dotenv

load_dotenv()

HORA_PERU = timezone(timedelta(hours=-5))


def cliente():
    faltan = [v for v in ("B2_ACCESS_KEY_ID", "B2_SECRET_ACCESS_KEY", "B2_BUCKET_NAME", "B2_ENDPOINT", "B2_REGION")
              if not os.getenv(v)]
    if faltan:
        sys.exit(f"Faltan variables en el .env: {', '.join(faltan)}")
    return boto3.client(
        "s3", endpoint_url=os.environ["B2_ENDPOINT"],
        aws_access_key_id=os.environ["B2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["B2_SECRET_ACCESS_KEY"],
        region_name=os.environ["B2_REGION"], config=Config(signature_version="s3v4"),
    ), os.environ["B2_BUCKET_NAME"]


def fecha(texto, fin_de_dia=False):
    dia = datetime.strptime(texto, "%Y-%m-%d").replace(tzinfo=HORA_PERU)
    return dia + timedelta(days=1) if fin_de_dia else dia


def main():
    ap = argparse.ArgumentParser(description="Restaura archivos ocultos en Backblaze B2 (con vista previa)")
    ap.add_argument("--desde", help="Solo lo ocultado desde esta fecha (AAAA-MM-DD, hora de Perú)")
    ap.add_argument("--hasta", help="Solo lo ocultado hasta esta fecha incluida (AAAA-MM-DD)")
    ap.add_argument("--carpeta", help="Solo esta carpeta (por ejemplo ESTACIONES_TOTALES)")
    ap.add_argument("--incluir-internos", action="store_true", help="Incluir archivos que empiezan con _")
    ap.add_argument("--aplicar", action="store_true", help="Restaurar de verdad (por defecto solo muestra)")
    args = ap.parse_args()

    s3, bucket = cliente()

    versiones, marcas = [], []
    for pagina in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        versiones.extend(pagina.get("Versions", []))
        marcas.extend(pagina.get("DeleteMarkers", []))

    con_contenido = collections.defaultdict(list)
    for v in versiones:
        con_contenido[v["Key"]].append(v)

    candidatos, sin_version = [], []
    for m in marcas:
        if not m["IsLatest"]:
            continue                                   # la marca ya no es lo último: el archivo se volvió a subir
        clave = m["Key"]
        if not args.incluir_internos and clave.split("/", 1)[0].startswith("_"):
            continue
        if args.carpeta and not clave.startswith(args.carpeta.strip("/") + "/"):
            continue
        cuando = m["LastModified"].astimezone(HORA_PERU)
        if args.desde and cuando < fecha(args.desde):
            continue
        if args.hasta and cuando >= fecha(args.hasta, fin_de_dia=True):
            continue
        if not con_contenido.get(clave):
            sin_version.append(clave)
            continue
        candidatos.append((cuando, clave, m["VersionId"]))

    candidatos.sort()
    print(f"Bucket: {bucket}")
    print(f"Ocultos que se pueden restaurar con este filtro: {len(candidatos)}")
    if sin_version:
        print(f"Sin versión anterior (no hay nada que restaurar): {len(sin_version)}")

    if not candidatos:
        return 0

    por_dia = collections.Counter(c[0].strftime("%Y-%m-%d") for c in candidatos)
    print("\nOcultados por día:")
    for dia in sorted(por_dia):
        print(f"   {dia}   {por_dia[dia]:5d}")

    por_carpeta = collections.Counter(c[1].split("/", 1)[0] if "/" in c[1] else "(raíz)" for c in candidatos)
    print("\nPor carpeta:")
    for carpeta, n in por_carpeta.most_common():
        print(f"   {n:5d}  {carpeta}")

    print("\nDetalle (los primeros 40):")
    for cuando, clave, _ in candidatos[:40]:
        print(f"   {cuando.strftime('%Y-%m-%d %H:%M')}  {clave}")
    if len(candidatos) > 40:
        print(f"   ... y {len(candidatos) - 40} más")

    if not args.aplicar:
        print("\nNo se cambió nada. Para restaurar esto, repite el comando agregando --aplicar")
        return 0

    print(f"\nVas a restaurar {len(candidatos)} archivo(s).")
    if input("Escribe RESTAURAR para continuar: ").strip() != "RESTAURAR":
        print("Cancelado, no se cambió nada.")
        return 1

    hechos, fallos = 0, []
    for _, clave, version_marca in candidatos:
        try:
            # Borrar la MARCA (no el archivo) devuelve a la vista la versión anterior
            s3.delete_object(Bucket=bucket, Key=clave, VersionId=version_marca)
            hechos += 1
        except Exception as error:
            fallos.append((clave, str(error)[:120]))
    print(f"Restaurados: {hechos}")
    for clave, motivo in fallos:
        print(f"   FALLÓ {clave}: {motivo}")
    return 0 if not fallos else 2


if __name__ == "__main__":
    sys.exit(main())
