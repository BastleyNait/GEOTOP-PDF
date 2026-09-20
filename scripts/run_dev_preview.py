"""
Levanta la aplicación en local con un backend S3 falso y datos de ejemplo
(usuario, un par de certificados), para revisar la interfaz sin necesitar
credenciales reales de Backblaze. Solo para desarrollo.

Uso: venv/Scripts/python.exe scripts/run_dev_preview.py
Queda en http://127.0.0.1:5055 — usuario demo@empresa.com / demodemo123
"""
import io
import os
import sys
from datetime import datetime, timezone

os.environ.setdefault("B2_ACCESS_KEY_ID", "dummy")
os.environ.setdefault("B2_SECRET_ACCESS_KEY", "dummy")
os.environ.setdefault("B2_BUCKET_NAME", "dummy-bucket")
os.environ.setdefault("B2_ENDPOINT", "https://example.com")
os.environ.setdefault("B2_REGION", "us-east-1")
os.environ.setdefault("FLASK_SECRET_KEY", "clave-de-prueba")
os.environ.setdefault("PUBLIC_URL", "https://demo.ejemplo.com")
os.environ.setdefault("COMPANY_NAME", "GEOTOP AQP (vista previa)")
os.environ.setdefault("SIGNING_TIMESTAMP_URL", "http://freetsa.org/tsr")

sys.path.insert(0, ".")


class FakeBody:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data


class FakeS3:
    def __init__(self):
        self.objects = {}

    class exceptions:
        class NoSuchKey(Exception):
            pass

    def put_object(self, Bucket, Key, Body=b"", **kwargs):
        data = Body.read() if hasattr(Body, "read") else Body
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.objects[Key] = data or b""

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise self.exceptions.NoSuchKey()
        return {"Body": FakeBody(self.objects[Key])}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise Exception("404")
        return {}

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)

    def delete_objects(self, Bucket, Delete):
        for item in Delete.get("Objects", []):
            self.objects.pop(item["Key"], None)

    def copy_object(self, Bucket, CopySource, Key):
        self.objects[Key] = self.objects.get(CopySource["Key"], b"")

    def generate_presigned_url(self, operation, Params, ExpiresIn=3600):
        return f"https://fake-presigned/{Params.get('Key', '')}"

    def get_paginator(self, name):
        s3 = self

        class Paginator:
            def paginate(self, Bucket, Prefix=None, **kwargs):
                claves = [k for k in s3.objects if not Prefix or k.startswith(Prefix)]
                contenidos = [
                    {"Key": k, "ETag": '"fakeetag"', "Size": len(s3.objects[k]), "LastModified": datetime.now(timezone.utc)}
                    for k in claves
                ]
                yield {"Contents": contenidos}

        return Paginator()


_fake = FakeS3()


def fake_boto_client(service, **kwargs):
    return _fake


import boto3  # noqa: E402
boto3.client = fake_boto_client

from geotop_saas import create_app, users, certificates, activity  # noqa: E402
from geotop_saas.config import tenant_from_env  # noqa: E402
from geotop_saas.storage import Storage  # noqa: E402
from reportlab.pdfgen import canvas as _canvas  # noqa: E402

app = create_app()
tenant = tenant_from_env()
storage = Storage(tenant.storage)

admin = users.create_user(storage, "María Pérez", "demo@empresa.com", "demodemo123", role="admin")
users.create_user(storage, "Juan Ramírez", "juan@empresa.com", "demodemo123", role="operador")

for i in range(3):
    buffer = io.BytesIO()
    c = _canvas.Canvas(buffer, pagesize=(612, 792))
    c.drawString(100, 700, f"Certificado de calibración #{i+1}")
    c.save()
    registro = certificates.process(storage, tenant, [buffer.getvalue()], f"certificado_{i+1}.pdf", "certificados", sign=False)
    activity.log(storage, "certificado.emitido", actor=admin, target=registro["key"], certificate_id=registro["id"], filename=registro["filename"])

puerto = int(os.environ.get("PORT", "5055"))
print("Datos de ejemplo listos. Usuario: demo@empresa.com / demodemo123")
print(f"Verificación pública de ejemplo: http://127.0.0.1:{puerto}/v/" + registro["id"])
app.run(host="127.0.0.1", port=puerto, debug=False)
