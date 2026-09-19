"""
Acceso al bucket S3 compatible, siempre en memoria.

Ninguna función escribe en disco: en Vercel (y en cualquier entorno
serverless) el sistema de archivos es de solo lectura salvo /tmp, y los
archivos no sobreviven entre peticiones.

La subida del archivo original la hace el navegador directo al bucket con
una URL firmada, porque el cuerpo de una petición a una función serverless
está limitado a unos 4.5 MB y los certificados escaneados pesan más.
"""

import json
import re
import threading
import time
import unicodedata

import boto3
from botocore.client import Config

_clients = {}
_clients_lock = threading.Lock()


def get_client(storage):
    """Un cliente boto3 por bucket, reutilizado entre peticiones."""
    key = (storage.endpoint, storage.access_key_id, storage.bucket)
    with _clients_lock:
        client = _clients.get(key)
        if client is None:
            client = boto3.client(
                "s3",
                endpoint_url=storage.endpoint,
                aws_access_key_id=storage.access_key_id,
                aws_secret_access_key=storage.secret_access_key,
                region_name=storage.region,
                config=Config(signature_version="s3v4"),
            )
            _clients[key] = client
        return client


def safe_key(name):
    """
    Convierte un nombre de archivo en una clave segura para el bucket.
    Mantiene el criterio de la versión anterior: solo letras, números y _ . / -
    """
    normalized = unicodedata.normalize("NFKD", name or "")
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    ascii_name = ascii_name.replace(" ", "_")
    return re.sub(r"[^a-zA-Z0-9_./-]", "_", ascii_name).strip("/") or "documento.pdf"


class Storage:
    """Operaciones sobre el bucket de una empresa."""

    def __init__(self, config):
        self.config = config
        self.client = get_client(config)

    # ----- subida directa desde el navegador -----

    def presign_put(self, key, content_type="application/pdf", expires=900):
        """URL firmada para que el navegador suba el archivo sin pasar por el servidor."""
        return self.client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.config.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=expires,
        )

    def presign_get(self, key, expires=3600, download_name=None):
        """URL firmada de lectura, para buckets privados."""
        params = {"Bucket": self.config.bucket, "Key": key}
        if download_name:
            params["ResponseContentDisposition"] = f'attachment; filename="{download_name}"'
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=expires)

    # ----- lectura y escritura en memoria -----

    def get_bytes(self, key):
        response = self.client.get_object(Bucket=self.config.bucket, Key=key)
        return response["Body"].read()

    def put_bytes(self, key, data, content_type="application/pdf"):
        self.client.put_object(
            Bucket=self.config.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def get_json(self, key):
        try:
            return json.loads(self.get_bytes(key).decode("utf-8"))
        except self.client.exceptions.NoSuchKey:
            return None
        except Exception:
            return None

    def put_json(self, key, data):
        payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        return self.put_bytes(key, payload, content_type="application/json")

    def exists(self, key):
        try:
            self.client.head_object(Bucket=self.config.bucket, Key=key)
            return True
        except Exception:
            return False

    def delete(self, key):
        self.client.delete_object(Bucket=self.config.bucket, Key=key)

    def delete_many(self, keys):
        keys = list(keys)
        for start in range(0, len(keys), 1000):
            lote = [{"Key": k} for k in keys[start:start + 1000]]
            if lote:
                self.client.delete_objects(
                    Bucket=self.config.bucket, Delete={"Objects": lote}
                )

    def copy(self, source_key, target_key):
        self.client.copy_object(
            Bucket=self.config.bucket,
            CopySource={"Bucket": self.config.bucket, "Key": source_key},
            Key=target_key,
        )

    def move(self, source_key, target_key):
        self.copy(source_key, target_key)
        self.delete(source_key)

    # ----- listados -----

    def list_objects(self, prefix=None):
        """
        Lista el bucket recorriendo todas las páginas.
        list_objects_v2 devuelve como máximo 1000 claves por llamada.
        """
        params = {"Bucket": self.config.bucket}
        if prefix:
            params["Prefix"] = prefix

        paginator = self.client.get_paginator("list_objects_v2")
        archivos = []
        for page in paginator.paginate(**params):
            for obj in page.get("Contents", []):
                archivos.append({
                    "name": obj["Key"],
                    "id": obj["ETag"].strip('"'),
                    "size": obj["Size"],
                    "upload_timestamp": int(obj["LastModified"].timestamp() * 1000),
                    "last_modified": obj["LastModified"],
                })
        return archivos


class CachedStorage(Storage):
    """
    Igual que Storage, pero guarda el listado completo unos segundos.
    Evita pedirle el listado al bucket en cada página del explorador.
    """

    def __init__(self, config, ttl=60):
        super().__init__(config)
        self.ttl = ttl
        self._cache = None
        self._cached_at = 0
        self._lock = threading.Lock()

    def list_objects(self, prefix=None):
        if prefix:
            return super().list_objects(prefix)

        with self._lock:
            if self._cache is not None and time.time() - self._cached_at < self.ttl:
                return self._cache

        archivos = super().list_objects()
        with self._lock:
            self._cache = archivos
            self._cached_at = time.time()
        return archivos

    def invalidate(self):
        with self._lock:
            self._cache = None

    def put_bytes(self, key, data, content_type="application/pdf"):
        result = super().put_bytes(key, data, content_type)
        self.invalidate()
        return result

    def delete(self, key):
        super().delete(key)
        self.invalidate()

    def delete_many(self, keys):
        super().delete_many(keys)
        self.invalidate()

    def copy(self, source_key, target_key):
        super().copy(source_key, target_key)
        self.invalidate()
