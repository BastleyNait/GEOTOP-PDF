"""
Pruebas del borrado seguro. No usan Backblaze: un bucket falso en memoria imita
lo que hace de verdad (incluido aceptar copiar un archivo sobre sí mismo).

Uso, desde la raíz del proyecto:
    python -m unittest tests.test_eliminacion_segura -v
"""
import importlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA_TRABAJO = tempfile.mkdtemp(prefix="geotop_tests_")

for nombre, valor in {
    "B2_ACCESS_KEY_ID": "dummy", "B2_SECRET_ACCESS_KEY": "dummy", "B2_BUCKET_NAME": "bucket-falso",
    "B2_ENDPOINT": "https://example.com", "B2_REGION": "us-east-1", "FLASK_SECRET_KEY": "prueba",
}.items():
    os.environ[nombre] = valor
os.environ.pop("APP_PASSWORD", None)

sys.path.insert(0, RAIZ)
os.chdir(CARPETA_TRABAJO)          # uploads/ y el log se crean aquí, no en el proyecto
legacy = importlib.import_module("app")
import logging
logging.disable(logging.CRITICAL)   # el log de la app es muy verboso (DEBUG de botocore)


from botocore.exceptions import ClientError


def sin_objeto():
    return ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")


class S3Falso:
    """Lo mínimo de boto3 que usa app.py, con el comportamiento real de B2."""

    def __init__(self):
        self.objetos = {}          # clave -> bytes
        self.borrados = []         # claves en el orden en que se pidió borrarlas
        self.claves_con_error = set()

    # --- carga inicial
    def poner(self, clave, datos=b"%PDF-1.4 falso"):
        self.objetos[clave] = datos

    # --- listado
    def get_paginator(self, nombre):
        assert nombre == "list_objects_v2"
        fake = self

        class Paginador:
            def paginate(self, Bucket, Prefix=None, **kw):
                claves = sorted(k for k in fake.objetos if not Prefix or k.startswith(Prefix))
                for i in range(0, max(len(claves), 1), 1000):
                    lote = claves[i:i + 1000]
                    yield {"Contents": [{
                        "Key": k, "ETag": '"x"', "Size": len(fake.objetos[k]),
                        "LastModified": datetime(2026, 1, 1, tzinfo=timezone.utc),
                    } for k in lote]} if lote else {}
        return Paginador()

    # --- lectura / escritura
    def head_object(self, Bucket, Key):
        if Key not in self.objetos:
            raise sin_objeto()
        return {}

    def put_object(self, Bucket, Key, Body=b"", **kw):
        self.objetos[Key] = Body if isinstance(Body, bytes) else Body.read()

    def upload_fileobj(self, Fileobj, Bucket, Key, ExtraArgs=None):
        self.objetos[Key] = Fileobj.read()

    def copy_object(self, CopySource, Bucket, Key):
        # B2 acepta copiar un archivo sobre sí mismo (se comprobó contra el bucket real)
        self.objetos[Key] = self.objetos[CopySource["Key"]]

    # --- borrado
    def delete_object(self, Bucket, Key, **kw):
        self.borrados.append(Key)
        self.objetos.pop(Key, None)

    def delete_objects(self, Bucket, Delete):
        hechos, errores = [], []
        for o in Delete["Objects"]:
            self.borrados.append(o["Key"])
            if o["Key"] in self.claves_con_error:
                errores.append({"Key": o["Key"], "Code": "AccessDenied", "Message": "sin permiso"})
            else:
                self.objetos.pop(o["Key"], None)
                hechos.append({"Key": o["Key"]})
        return {"Deleted": hechos, "Errors": errores}


def bucket_de_prueba():
    """~1.550 objetos: carpetas grandes, minúsculas raras, archivos internos y del raíz."""
    b = S3Falso()
    for i in range(700):
        b.poner(f"ESTACIONES_TOTALES/cert_{i:04d}.pdf")
    for i in range(400):
        b.poner(f"NIVELES_AUTOMATICOS/cert_{i:04d}.pdf")
    for i in range(300):
        b.poner(f"GPS_DIFERENCIALES/cert_{i:04d}.pdf")
    for i in range(60):
        b.poner(f"CERTIFICADOS_DE_COLIMADOR/cert_{i:04d}.pdf")
    b.poner("certificados/uno.pdf")
    b.poner("estaciones_totales/prueba.pdf")
    b.poner("hola/.folder_placeholder", b"")
    b.poner("suelto_en_la_raiz.pdf")
    for k in ("_usuarios/index.json", "_actividad/2026-09.json", "_config/overrides.json",
              "_registro/abc123.json", "_registro/porclave/zzz.json", "_entrada/tmp.pdf"):
        b.poner(k, b"{}")
    return b


class Base(unittest.TestCase):
    def setUp(self):
        os.environ.pop("APP_PASSWORD", None)
        self.s3 = bucket_de_prueba()
        legacy.get_s3_client = lambda: self.s3
        legacy.invalidate_files_cache()
        self.cliente = legacy.app.test_client()
        self.total = len(self.s3.objetos)

    def visibles(self, prefijo):
        return sorted(k for k in self.s3.objetos if k.startswith(prefijo))


class TestBorradoSoloPorPost(Base):
    def test_get_no_borra_nada(self):
        for url in ("/delete/ESTACIONES_TOTALES/cert_0001.pdf", "/delete_folder/ESTACIONES_TOTALES"):
            r = self.cliente.get(url)
            self.assertEqual(r.status_code, 405, f"GET {url} debería estar prohibido")
        self.assertEqual(len(self.s3.objetos), self.total)
        self.assertEqual(self.s3.borrados, [])

    def test_un_archivo_borra_solo_ese_archivo(self):
        r = self.cliente.post("/delete/ESTACIONES_TOTALES/cert_0001.pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.s3.borrados, ["ESTACIONES_TOTALES/cert_0001.pdf"])
        self.assertEqual(len(self.s3.objetos), self.total - 1)


class TestCarpetas(Base):
    def test_sin_nombre_de_confirmacion_no_borra(self):
        r = self.cliente.post("/delete_folder/ESTACIONES_TOTALES")
        self.assertEqual(r.status_code, 400)
        r = self.cliente.post("/delete_folder/ESTACIONES_TOTALES", data={"confirm_name": "estaciones_totales"})
        self.assertEqual(r.status_code, 400, "el nombre debe coincidir exacto, mayúsculas incluidas")
        self.assertEqual(self.s3.borrados, [])

    def test_con_nombre_exacto_borra_solo_esa_carpeta(self):
        r = self.cliente.post("/delete_folder/ESTACIONES_TOTALES", data={"confirm_name": "ESTACIONES_TOTALES"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["deleted"], 700)
        self.assertEqual(self.visibles("ESTACIONES_TOTALES/"), [])
        # lo demás sigue intacto, incluida la carpeta parecida en minúsculas
        self.assertEqual(len(self.visibles("NIVELES_AUTOMATICOS/")), 400)
        self.assertEqual(len(self.visibles("estaciones_totales/")), 1)
        self.assertEqual(len(self.s3.objetos), self.total - 700)

    def test_carpeta_de_mas_de_1000_se_borra_completa(self):
        for i in range(1300):
            self.s3.poner(f"GRANDE/cert_{i:04d}.pdf")
        r = self.cliente.post("/delete_folder/GRANDE", data={"confirm_name": "GRANDE"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["deleted"], 1300)

    def test_rutas_raras_no_borran_nada(self):
        for ruta in (".", "..", "%2E%2E", "%2F", "root", "%20", "*", "ESTACIONES", "ESTACIONES_TOTALES/.."):
            r = self.cliente.post(f"/delete_folder/{ruta}", data={"confirm_name": ruta})
            self.assertNotEqual(r.status_code, 200, f"/delete_folder/{ruta}")
        for ruta in (".", "..", "%2E%2E%2F%2E%2E%2Fx", "ESTACIONES_TOTALES/", "%20", "*"):
            self.cliente.post(f"/delete/{ruta}")
        self.assertEqual(len(self.s3.objetos), self.total, f"se borró algo: {self.s3.borrados[:5]}")

    def test_error_parcial_del_bucket_no_se_da_por_bueno(self):
        self.s3.claves_con_error = {"GPS_DIFERENCIALES/cert_0007.pdf"}
        r = self.cliente.post("/delete_folder/GPS_DIFERENCIALES", data={"confirm_name": "GPS_DIFERENCIALES"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("No se pudieron eliminar", r.get_json()["error"])


class TestArchivosDelSistema(Base):
    def test_no_aparecen_en_el_explorador(self):
        carpetas = self.cliente.get("/api/folders").get_json()["folders"]
        self.assertFalse([c for c in carpetas if c.startswith("_")], carpetas.keys())
        listado = self.cliente.get("/api/files?offset=0").get_json()
        self.assertFalse([f for f in listado["files"] if f["name"].startswith("_")])
        self.assertEqual(listado["total"], self.total - 7)   # 6 internos + el marcador de carpeta 'hola'

    def test_no_se_pueden_borrar_ni_mover(self):
        for k in ("_usuarios/index.json", "_registro/abc123.json", "_registro/porclave/zzz.json"):
            r = self.cliente.post(f"/delete/{k}")
            self.assertEqual(r.status_code, 400, k)
        r = self.cliente.post("/delete_folder/_registro", data={"confirm_name": "_registro"})
        self.assertEqual(r.status_code, 400)
        self.cliente.post("/move_file", data={"old_path": "_usuarios/index.json", "new_folder": "GPS_DIFERENCIALES"})
        self.cliente.post("/move_file", data={"old_path": "GPS_DIFERENCIALES/cert_0001.pdf", "new_folder": "_registro"})
        self.assertIn("_usuarios/index.json", self.s3.objetos)
        self.assertIn("GPS_DIFERENCIALES/cert_0001.pdf", self.s3.objetos)
        self.assertEqual(self.s3.borrados, [])

    def test_no_se_pueden_crear_carpetas_reservadas(self):
        self.cliente.post("/create_folder", data={"folder_name": "_secreto", "parent_folder": "root"})
        self.assertFalse(self.visibles("_secreto"))


class TestMover(Base):
    def test_mover_a_la_misma_carpeta_no_borra_el_archivo(self):
        # El bug real: B2 acepta copiar sobre sí mismo y el delete final ocultaba el archivo
        self.cliente.post("/move_file", data={"old_path": "GPS_DIFERENCIALES/cert_0001.pdf",
                                              "new_folder": "GPS_DIFERENCIALES"})
        self.assertIn("GPS_DIFERENCIALES/cert_0001.pdf", self.s3.objetos)
        self.assertEqual(self.s3.borrados, [])

    def test_mover_a_otra_carpeta_funciona(self):
        self.s3.poner("GPS_DIFERENCIALES/unico_1.pdf", b"contenido")
        self.cliente.post("/move_file", data={"old_path": "GPS_DIFERENCIALES/unico_1.pdf",
                                              "new_folder": "NIVELES_AUTOMATICOS"})
        self.assertNotIn("GPS_DIFERENCIALES/unico_1.pdf", self.s3.objetos)
        self.assertEqual(self.s3.objetos["NIVELES_AUTOMATICOS/unico_1.pdf"], b"contenido")

    def test_mover_no_pisa_un_archivo_que_ya_existe(self):
        # cert_0001.pdf existe en las dos carpetas, con contenido distinto
        self.s3.poner("GPS_DIFERENCIALES/cert_0001.pdf", b"AAA")
        self.s3.poner("NIVELES_AUTOMATICOS/cert_0001.pdf", b"BBB")
        self.cliente.post("/move_file", data={"old_path": "GPS_DIFERENCIALES/cert_0001.pdf",
                                              "new_folder": "NIVELES_AUTOMATICOS"})
        self.assertEqual(self.s3.objetos["NIVELES_AUTOMATICOS/cert_0001.pdf"], b"BBB")
        self.assertEqual(self.s3.objetos["GPS_DIFERENCIALES/cert_0001.pdf"], b"AAA")
        self.assertEqual(self.s3.borrados, [])

    def test_no_borra_el_original_si_la_copia_no_quedo(self):
        self.s3.poner("GPS_DIFERENCIALES/unico_2.pdf", b"contenido")
        original = self.s3.copy_object
        self.s3.copy_object = lambda **kw: None          # la "copia" no crea nada
        self.cliente.post("/move_file", data={"old_path": "GPS_DIFERENCIALES/unico_2.pdf",
                                              "new_folder": "NIVELES_AUTOMATICOS"})
        self.s3.copy_object = original
        self.assertIn("GPS_DIFERENCIALES/unico_2.pdf", self.s3.objetos)


class TestPaginacion(Base):
    def test_offset_no_salta_archivos_despues_de_eliminar(self):
        primera = self.cliente.get("/api/files?folder=GPS_DIFERENCIALES&sort=name&dir=asc&offset=0").get_json()
        nombres = [f["name"] for f in primera["files"]]
        self.assertEqual(len(nombres), 50)
        self.cliente.post(f"/delete/{nombres[10]}")                   # se elimina una fila ya cargada
        segunda = self.cliente.get(
            "/api/files?folder=GPS_DIFERENCIALES&sort=name&dir=asc&offset=49").get_json()   # 50 cargadas - 1
        self.assertEqual(segunda["files"][0]["name"], "GPS_DIFERENCIALES/cert_0050.pdf",
                         "con paginación por página este archivo se habría saltado")


class TestSubida(Base):
    def pdf(self):
        from reportlab.pdfgen import canvas
        b = io.BytesIO()
        c = canvas.Canvas(b)
        c.drawString(100, 700, "prueba")
        c.save()
        return b.getvalue()

    def subir(self, **campos):
        datos = {"files": (io.BytesIO(self.pdf()), "certificado nuevo.pdf"), "qr_file_index": "0"}
        datos.update(campos)
        return self.cliente.post("/upload", data=datos, content_type="multipart/form-data")

    def test_sin_carpeta_no_sube_nada(self):
        antes = dict(self.s3.objetos)
        r = self.subir()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.s3.objetos, antes)

    def test_carpeta_interna_o_raiz_no_sube_nada(self):
        antes = dict(self.s3.objetos)
        for carpeta in ("_registro", "root", ".."):
            self.subir(target_folder=carpeta)
        self.assertEqual(self.s3.objetos, antes)

    def test_con_carpeta_sube_donde_se_pidio(self):
        r = self.subir(target_folder="GPS_DIFERENCIALES")
        self.assertEqual(r.status_code, 200)
        self.assertIn("GPS_DIFERENCIALES/certificado_nuevo.pdf", self.s3.objetos)
        self.assertFalse(self.visibles("certificados/certificado_nuevo"))


class TestAccesoOpcional(Base):
    def test_sin_contrasena_configurada_todo_abre_como_antes(self):
        self.assertEqual(self.cliente.get("/files").status_code, 200)

    def test_con_contrasena_nadie_entra_ni_borra_sin_credenciales(self):
        import base64
        os.environ["APP_PASSWORD"] = "secreta"
        try:
            for metodo, url in (("get", "/"), ("get", "/files"), ("get", "/api/files"),
                                ("post", "/delete/ESTACIONES_TOTALES/cert_0001.pdf"),
                                ("post", "/delete_folder/ESTACIONES_TOTALES")):
                r = getattr(self.cliente, metodo)(url)
                self.assertEqual(r.status_code, 401, f"{metodo} {url}")
            malas = {"Authorization": "Basic " + base64.b64encode(b"geotop:otra").decode()}
            self.assertEqual(self.cliente.get("/files", headers=malas).status_code, 401)
            buenas = {"Authorization": "Basic " + base64.b64encode(b"geotop:secreta").decode()}
            self.assertEqual(self.cliente.get("/files", headers=buenas).status_code, 200)
            self.assertEqual(self.s3.borrados, [])
        finally:
            os.environ.pop("APP_PASSWORD", None)


class TestJavascriptDeLasPlantillas(Base):
    """Renderiza las páginas y revisa que su JavaScript compile (necesita node)."""

    def test_sintaxis_js(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node no está instalado")
        import re
        for url in ("/files", "/files/GPS_DIFERENCIALES", "/"):
            html = self.cliente.get(url).get_data(as_text=True)
            for i, bloque in enumerate(re.findall(r"<script>(.*?)</script>", html, re.S)):
                ruta = os.path.join(CARPETA_TRABAJO, f"bloque_{abs(hash(url))}_{i}.js")
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(bloque)
                r = subprocess.run([node, "--check", ruta], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f"{url} bloque {i}: {r.stderr[:400]}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
