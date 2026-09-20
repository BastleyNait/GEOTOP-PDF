"""
Prueba de humo: ejercita las rutas principales (usuarios, actividad, QR,
emisión y anulación de certificados, alta de empresas) con un backend S3
falso en memoria, para no depender de credenciales reales de Backblaze.

Uso: venv/Scripts/python.exe scripts/smoke_test.py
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
os.environ.setdefault("ADMIN_PASSWORD", "clavevieja123")
os.environ.setdefault("PUBLIC_URL", "https://demo.ejemplo.com")

sys.path.insert(0, ".")


class FakeBody:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data


class FakeS3:
    """
    Backend S3 mínimo en memoria: solo lo que usa storage.py.

    Cada bucket guarda sus objetos por separado, igual que en producción: si
    se compartieran, una empresa vería la configuración de otra y la prueba
    no serviría para detectar justamente eso.
    """

    def __init__(self):
        self.buckets = {}  # bucket -> {key: bytes}

    class exceptions:
        class NoSuchKey(Exception):
            pass

    def contenido(self, bucket):
        return self.buckets.setdefault(bucket, {})

    def put_object(self, Bucket, Key, Body=b"", **kwargs):
        data = Body.read() if hasattr(Body, "read") else Body
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.contenido(Bucket)[Key] = data or b""

    def get_object(self, Bucket, Key):
        objetos = self.contenido(Bucket)
        if Key not in objetos:
            raise self.exceptions.NoSuchKey()
        return {"Body": FakeBody(objetos[Key])}

    def head_object(self, Bucket, Key):
        if Key not in self.contenido(Bucket):
            raise Exception("404")
        return {}

    def delete_object(self, Bucket, Key):
        self.contenido(Bucket).pop(Key, None)

    def delete_objects(self, Bucket, Delete):
        objetos = self.contenido(Bucket)
        for item in Delete.get("Objects", []):
            objetos.pop(item["Key"], None)

    def copy_object(self, Bucket, CopySource, Key):
        origen = self.contenido(CopySource["Bucket"]).get(CopySource["Key"], b"")
        self.contenido(Bucket)[Key] = origen

    def generate_presigned_url(self, operation, Params, ExpiresIn=3600):
        return f"https://fake-presigned/{Params.get('Key', '')}"

    def get_paginator(self, name):
        s3 = self

        class Paginator:
            def paginate(self, Bucket, Prefix=None, **kwargs):
                objetos = s3.contenido(Bucket)
                claves = [k for k in objetos if not Prefix or k.startswith(Prefix)]
                contenidos = [
                    {
                        "Key": k,
                        "ETag": '"fakeetag"',
                        "Size": len(objetos[k]),
                        "LastModified": datetime.now(timezone.utc),
                    }
                    for k in claves
                ]
                yield {"Contents": contenidos}

        return Paginator()


_fake_clients = {}


def fake_boto_client(service, **kwargs):
    endpoint = kwargs.get("endpoint_url", "default")
    if endpoint not in _fake_clients:
        _fake_clients[endpoint] = FakeS3()
    return _fake_clients[endpoint]


import boto3  # noqa: E402
boto3.client = fake_boto_client

from geotop_saas import create_app  # noqa: E402

app = create_app()
app.testing = True
cliente = app.test_client()

fallos = []


def check(nombre, condicion, extra=""):
    estado = "OK" if condicion else "FALLA"
    print(f"[{estado}] {nombre} {extra}")
    if not condicion:
        fallos.append(nombre)


# 1. Sin sesión, / redirige a /entrar
r = cliente.get("/")
check("GET / sin sesión redirige", r.status_code == 302 and "/entrar" in r.headers.get("Location", ""), str(r.status_code))

# 2. /entrar muestra el formulario de migración (hay ADMIN_PASSWORD, cero usuarios)
r = cliente.get("/entrar")
check("GET /entrar (migración) 200", r.status_code == 200)
check("GET /entrar contiene el campo de migración", b"current_password" in r.data)

# 3. Migración con contraseña incorrecta falla
r = cliente.post("/entrar", data={"current_password": "mala", "name": "Prueba", "email": "a@a.com", "password": "12345678"})
check("Migración con contraseña incorrecta muestra error", r.status_code == 200 and "correcta" in r.get_data(as_text=True))

# 4. Migración correcta crea el primer admin y entra
r = cliente.post("/entrar", data={
    "current_password": "clavevieja123",
    "name": "María Pérez",
    "email": "maria@empresa.com",
    "password": "supersegura123",
}, follow_redirects=False)
check("Migración correcta redirige a /", r.status_code == 302 and r.headers.get("Location", "").endswith("/"), str(r.headers.get("Location")))

# 5. Ya logueada, / responde 200 y muestra el nombre
r = cliente.get("/")
check("GET / autenticada 200", r.status_code == 200)
check("Muestra el nombre del usuario en el menú", "María Pérez".encode("utf-8") in r.data)

# 6. Segundo login (nueva sesión) con correo/contraseña normal
cliente2 = app.test_client()
r = cliente2.post("/entrar", data={"email": "maria@empresa.com", "password": "supersegura123"}, follow_redirects=False)
check("Login normal tras migración redirige", r.status_code == 302)

# 7. Páginas nuevas
for ruta in ["/usuarios", "/actividad", "/ajustes", "/ajustes/qr"]:
    r = cliente.get(ruta)
    check(f"GET {ruta} 200", r.status_code == 200, str(r.status_code))

# 8. Crear un segundo usuario (operador)
r = cliente.post("/usuarios", data={"name": "Juan Operador", "email": "juan@empresa.com", "password": "otraclave123", "role": "operador"}, follow_redirects=True)
check("Crear usuario operador 200", r.status_code == 200)
check("El nuevo usuario aparece en /usuarios", b"Juan Operador" in cliente.get("/usuarios").data)

# 9. Guardar posición del QR
r = cliente.post("/api/ajustes/qr", json={"x": 100, "y": 200, "size": 60, "page": "first"})
check("POST /api/ajustes/qr 200", r.status_code == 200, r.get_data(as_text=True))

# 10. Subir y procesar un certificado de prueba (PDF real, generado con reportlab)
from reportlab.pdfgen import canvas as _canvas  # noqa: E402

_buffer = io.BytesIO()
_c = _canvas.Canvas(_buffer, pagesize=(612, 792))
_c.drawString(100, 700, "Certificado de prueba")
_c.save()
PDF_MINIMO = _buffer.getvalue()
r = cliente.post("/api/subidas", json={"files": [{"filename": "certificado.pdf"}]})
check("POST /api/subidas 200", r.status_code == 200, r.get_data(as_text=True))
datos_subida = r.get_json()
clave_temporal = datos_subida["uploads"][0]["key"]
# Como generate_presigned_url es falso, escribimos directo en el bucket falso:
for cliente_falso in _fake_clients.values():
    cliente_falso.contenido(os.environ["B2_BUCKET_NAME"])[clave_temporal] = PDF_MINIMO

r = cliente.post("/api/procesar", json={"keys": [clave_temporal], "filename": "certificado.pdf", "folder": "certificados"})
check("POST /api/procesar 200", r.status_code == 200, r.get_data(as_text=True))
if r.status_code == 200:
    certificado = r.get_json()["certificate"]
    check("El certificado quedó marcado como no firmado (firma no activada)", certificado["signature"]["signed"] is False)

    # 11. Verificación pública
    r = cliente.get(f"/v/{certificado['id']}")
    check("GET /v/<id> pública 200", r.status_code == 200)

    # 12. Anular certificado (requiere admin: María lo es)
    r = cliente.post(f"/api/certificados/{certificado['id']}/anular", json={"revoked": True, "reason": "prueba"})
    check("POST anular 200", r.status_code == 200, r.get_data(as_text=True))

# 13. Actividad registrada
r = cliente.get("/actividad")
texto = r.get_data(as_text=True)
check("Actividad muestra 'emitió un certificado'", "emitió un certificado" in texto)
check("Actividad muestra 'anuló un certificado'", "anuló un certificado" in texto)

# 14. Un operador no puede entrar a /usuarios (403)
cliente3 = app.test_client()
cliente3.post("/entrar", data={"email": "juan@empresa.com", "password": "otraclave123"})
r = cliente3.get("/usuarios")
check("Operador no puede ver /usuarios (403)", r.status_code == 403, str(r.status_code))

# 14b. Identidad: logo por empresa
r = cliente.get("/ajustes/identidad")
check("GET /ajustes/identidad 200", r.status_code == 200, str(r.status_code))
check("Sin logo cargado se muestra el monograma", b"monograma" in r.data)

PNG_MINIMO = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
r = cliente.post("/ajustes/identidad", data={
    "company_name": "Empresa Renombrada",
    "primary_color": "#123456",
    "logo": (io.BytesIO(PNG_MINIMO), "logo.png"),
}, content_type="multipart/form-data", follow_redirects=True)
check("Subir logo redirige bien", r.status_code == 200, str(r.status_code))

r = cliente.get("/marca/logo")
check("GET /marca/logo sirve el logo subido", r.status_code == 200 and r.data == PNG_MINIMO, str(r.status_code))
check("El logo se sirve con nosniff", r.headers.get("X-Content-Type-Options") == "nosniff")
check("El logo se sirve sin permitir ejecución", "default-src 'none'" in r.headers.get("Content-Security-Policy", ""))

r = cliente.get("/")
check("El nombre nuevo de la empresa se aplicó", "Empresa Renombrada".encode("utf-8") in r.data)
check("Ahora se usa el logo cargado", b"/marca/logo" in r.data)

# Un SVG con código se rechaza: se sirve desde nuestro propio dominio
SVG_CON_SCRIPT = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
r = cliente.post("/ajustes/identidad", data={
    "logo": (io.BytesIO(SVG_CON_SCRIPT), "malicioso.svg"),
}, content_type="multipart/form-data", follow_redirects=True)
check("Se rechaza un SVG con código", "no se puede usar como logo" in r.get_data(as_text=True))

r = cliente.get("/marca/logo")
check("El logo anterior sigue intacto tras el rechazo", r.data == PNG_MINIMO)

# Quitar el logo vuelve al monograma
r = cliente.post("/ajustes/identidad", data={"quitar_logo": "1"}, follow_redirects=True)
check("Quitar el logo vuelve al monograma", b"monograma" in r.data)

# 15. Panel de plataforma: sin CONTROL_BUCKET, avisa que no está configurado
r = cliente.get("/plataforma/entrar")
check("GET /plataforma/entrar sin configurar -> 503", r.status_code == 503, str(r.status_code))

# 16. Con CONTROL_BUCKET configurado, arranque y alta de empresa
os.environ["CONTROL_BUCKET"] = "control-bucket"
os.environ["CONTROL_ENDPOINT"] = "https://example.com"
os.environ["CONTROL_REGION"] = "us-east-1"
os.environ["CONTROL_ACCESS_KEY_ID"] = "dummy"
os.environ["CONTROL_SECRET_ACCESS_KEY"] = "dummy"
os.environ["PLATFORM_ADMIN_PASSWORD"] = "arranque123"

clientePlataforma = app.test_client()
r = clientePlataforma.get("/plataforma/entrar")
check("GET /plataforma/entrar (migración) 200", r.status_code == 200)

r = clientePlataforma.post("/plataforma/entrar", data={
    "current_password": "arranque123", "name": "Dueño", "email": "dueno@plataforma.com", "password": "clavefuerte123",
}, follow_redirects=False)
check("Migración de plataforma redirige", r.status_code == 302, str(r.headers.get("Location")))

r = clientePlataforma.get("/plataforma/")
check("GET /plataforma/ autenticado 200", r.status_code == 200)

r = clientePlataforma.post("/plataforma/nueva", data={
    "company_name": "Cliente Nuevo SAC",
    "host": "clientenuevo.ejemplo.com",
    "public_url": "https://clientenuevo.ejemplo.com",
    "plan": "basico",
    "storage_bucket": "cliente-nuevo",
    "storage_endpoint": "https://example.com",
    "storage_region": "us-east-1",
    "storage_access_key_id": "dummy",
    "storage_secret_access_key": "dummy",
    "admin_name": "Ana Admin",
    "admin_email": "ana@clientenuevo.com",
    "admin_password": "otraclavemas123",
}, follow_redirects=False)
check("Alta de empresa redirige al panel", r.status_code == 302, r.get_data(as_text=True)[:200])

r = clientePlataforma.get("/plataforma/")
check("La empresa nueva aparece en el panel", b"Cliente Nuevo SAC" in r.data)

# 17. La empresa recién dada de alta ya se puede usar por su dominio, sin redeploy
from geotop_saas import control as _control  # noqa: E402
_control.invalidate_dynamic_cache()

clienteNuevaEmpresa = app.test_client()
r = clienteNuevaEmpresa.get("/entrar", headers={"Host": "clientenuevo.ejemplo.com"})
check("GET /entrar en el dominio de la empresa nueva -> 200", r.status_code == 200, str(r.status_code))

r = clienteNuevaEmpresa.post("/entrar", data={"email": "ana@clientenuevo.com", "password": "otraclavemas123"},
                              headers={"Host": "clientenuevo.ejemplo.com"}, follow_redirects=False)
check("La admin de la empresa nueva puede entrar", r.status_code == 302, str(r.status_code))

r = clienteNuevaEmpresa.get("/", headers={"Host": "clientenuevo.ejemplo.com"})
check("GET / de la empresa nueva autenticada -> 200", r.status_code == 200, str(r.status_code))
check("Muestra la marca de la empresa nueva", "Cliente Nuevo SAC".encode("utf-8") in r.data)

r = clienteNuevaEmpresa.get("/ajustes", headers={"Host": "clientenuevo.ejemplo.com"})
check("GET /ajustes de una empresa con plan pago -> 200", r.status_code == 200, str(r.status_code))
check("Muestra el plan Básico", "Básico".encode("utf-8") in r.data or b"Basico" in r.data)

# 18. Con Stripe "activado" (clave falsa) pero sin precio configurado, el checkout falla con un error claro (no un 500)
os.environ["STRIPE_SECRET_KEY"] = "sk_test_falsa"
r = clienteNuevaEmpresa.get("/ajustes", headers={"Host": "clientenuevo.ejemplo.com"})
check("GET /ajustes con Stripe activado -> 200", r.status_code == 200, str(r.status_code))
r = clienteNuevaEmpresa.post("/api/facturacion/checkout", json={"plan": "profesional"}, headers={"Host": "clientenuevo.ejemplo.com"})
check("Checkout sin STRIPE_PRICE_PROFESIONAL -> 400 controlado", r.status_code == 400, r.get_data(as_text=True))
del os.environ["STRIPE_SECRET_KEY"]


if fallos:
    print(f"FALLARON {len(fallos)}: {fallos}")
    sys.exit(1)
print("Todo OK")
