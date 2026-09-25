from math import fabs
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, Response, jsonify
import os
import uuid
import logging
import re
import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
from datetime import datetime
import qrcode
from PyPDF2 import PdfReader, PdfWriter
from PyPDF2.errors import PdfReadError
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from io import BytesIO
import time
import threading
import hmac
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
load_dotenv()

# Configurar el registro
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('backblaze_uploader.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('backblaze_uploader')

app = Flask(__name__, static_folder='static')
app.secret_key = os.getenv('FLASK_SECRET_KEY', os.urandom(24))  # Clave secreta para mensajes flash

# Configuración para Backblaze B2 (S3 compatible) - usando variables de entorno
B2_ACCESS_KEY_ID = os.getenv('B2_ACCESS_KEY_ID')
B2_SECRET_ACCESS_KEY = os.getenv('B2_SECRET_ACCESS_KEY')
B2_BUCKET_NAME = os.getenv('B2_BUCKET_NAME')
B2_ENDPOINT = os.getenv('B2_ENDPOINT')
B2_REGION = os.getenv('B2_REGION')

# Verificar que todas las variables de entorno estén configuradas
required_env_vars = ['B2_ACCESS_KEY_ID', 'B2_SECRET_ACCESS_KEY', 'B2_BUCKET_NAME', 'B2_ENDPOINT', 'B2_REGION']
for var in required_env_vars:
    if not os.getenv(var):
        logger.error(f"Variable de entorno requerida no encontrada: {var}")
        raise ValueError(f"Variable de entorno requerida no encontrada: {var}")

# Configuración de carpetas
UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB máximo

# Paginación del explorador de archivos
FILES_PER_PAGE = 50

# Caché en memoria del listado del bucket (se invalida al subir, mover o eliminar)
FILES_CACHE_TTL = 60  # segundos
_files_cache = {'files': None, 'timestamp': 0}
_files_cache_lock = threading.Lock()

def invalidate_files_cache():
    with _files_cache_lock:
        _files_cache['files'] = None

# ---------------------------------------------------------------------------
# Protecciones contra borrados accidentales o automáticos
# ---------------------------------------------------------------------------

def is_internal_key(key):
    """
    Lo que empieza con guion bajo (_registro, _usuarios, _actividad, _config...)
    lo guarda el sistema para sí mismo. No son carpetas ni certificados del
    cliente: no se muestran en el explorador ni se pueden mover o eliminar.
    """
    return (key or '').lstrip('/').split('/', 1)[0].startswith('_')


def clean_path(path):
    """Normaliza una ruta recibida del navegador. Devuelve '' si no se puede usar."""
    path = (path or '').strip().strip('/')
    if not path or '\\' in path or any(part in ('', '.', '..') for part in path.split('/')):
        return ''
    return path


def request_origin():
    """Quién hizo el pedido: queda en el log junto a cada eliminación."""
    ip = request.headers.get('X-Real-IP') or request.headers.get('X-Forwarded-For') or request.remote_addr
    return f"ip={ip} agente={request.headers.get('User-Agent', '-')[:120]}"


@app.before_request
def require_login():
    """
    Acceso opcional con usuario y contraseña (HTTP Basic). Si APP_PASSWORD no
    está definida todo funciona como antes; al definirla, nadie puede ver ni
    tocar nada sin las credenciales (tampoco robots ni escáneres).
    """
    password = os.getenv('APP_PASSWORD', '')
    if not password:
        return None
    user = os.getenv('APP_USER', 'geotop')
    auth = request.authorization
    if (auth
            and hmac.compare_digest((auth.username or '').encode('utf-8'), user.encode('utf-8'))
            and hmac.compare_digest((auth.password or '').encode('utf-8'), password.encode('utf-8'))):
        return None
    return Response('Acceso restringido', 401, {'WWW-Authenticate': 'Basic realm="GEOTOP"'})

# Manejador de error para archivos demasiado grandes
@app.errorhandler(413)
def request_entity_too_large(error):
    """Maneja el error cuando el archivo es demasiado grande"""
    flash('El archivo es demasiado grande. El tamaño máximo permitido es 16MB.', 'error')
    return redirect(url_for('index'))

# Filtro para restar tiempo de un timestamp
@app.template_filter('subtract_seconds')
def subtract_seconds(timestamp, seconds):
    try:
        if not timestamp:
            return 0
        # Convertir a float si es string
        if isinstance(timestamp, str):
            timestamp = float(timestamp)
        else:
            timestamp = float(timestamp)
        # Si está en milisegundos, convertir segundos a milisegundos
        if timestamp > 1e12:
            seconds = seconds * 1000
        return timestamp - seconds
    except (ValueError, TypeError):
        return timestamp

# Filtro para formatear timestamps como fechas
@app.template_filter('datetime')
def format_datetime(timestamp):
    try:
        if not timestamp:
            return "no existe"
        # Convertir a float si es string
        if isinstance(timestamp, str):
            timestamp = float(timestamp)
        else:
            timestamp = float(timestamp)
        if timestamp > 1e12:  # si está en milisegundos
            timestamp = timestamp / 1000
        dt = datetime.fromtimestamp(timestamp)
        return dt.strftime('%d/%m/%Y %H:%M:%S')
    except (OSError, ValueError, TypeError):
        return f"Fecha inválida ({timestamp})"

def get_s3_client():
    """
    Crea y devuelve un cliente S3 para Backblaze B2
    """
    try:
        s3_client = boto3.client(
            's3',
            endpoint_url=B2_ENDPOINT,
            aws_access_key_id=B2_ACCESS_KEY_ID,
            aws_secret_access_key=B2_SECRET_ACCESS_KEY,
            region_name=B2_REGION,
            config=Config(signature_version='s3v4')
        )
        return s3_client
    except Exception as e:
        logger.error(f"Error al crear cliente S3: {str(e)}")
        return None
ex = 490
ey = 667
qr_size = 53
# qr_size = 58 
def add_qr_to_pdf(input_pdf_path, output_pdf_path, qr_url, x=ex, y=ey):
    """
    Añade un código QR a un PDF existente en la posición especificada.
    
    CONFIGURACIÓN DE POSICIÓN DEL QR:
    ================================
    Actualmente configurado para: PRIMERA PÁGINA (OPCIÓN 1)
    
    Para cambiar la posición del QR:
    1. PRIMERA PÁGINA (ACTUAL): Mantener OPCIÓN 1 activa, comentar OPCIÓN 2 y 3
    2. ÚLTIMA PÁGINA (SIMPLE): Comentar OPCIÓN 1, descomentar OPCIÓN 2
    3. ÚLTIMA PÁGINA (PERSONALIZABLE): Comentar OPCIÓN 1 y 2, descomentar OPCIÓN 3
    
    NOTA: Solo afecta al PDF que se sube a la nube, NO al PDF en blanco.
    
    Args:
        input_pdf_path: Ruta al archivo PDF original
        output_pdf_path: Ruta donde se guardará el PDF con el QR
        qr_url: URL para generar el código QR
        x: Posición X del código QR en el PDF (desde la izquierda) - Solo para OPCIÓN 1
        y: Posición Y del código QR en el PDF (desde abajo) - Solo para OPCIÓN 1
    """
    qr_img_path = None
    try:
        # Generar el código QR
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=0,
        )
        qr.add_data(qr_url)
        qr.make(fit=True)
        
        # Crear una imagen QR con fondo transparente
        qr_img = qr.make_image(fill_color="black", back_color="white")
        qr_img = qr_img.convert("RGBA")
        
        # Hacer que el fondo sea transparente (convertir el blanco a transparente)
        datas = qr_img.getdata()
        new_data = []
        for item in datas:
            # Si el pixel es blanco (255, 255, 255), hacerlo transparente
            if item[0] == 255 and item[1] == 255 and item[2] == 255:
                new_data.append((255, 255, 255, 0))  # RGBA con alpha=0 (transparente)
            else:
                new_data.append(item)
        
        qr_img.putdata(new_data)
        
        # Guardar la imagen temporal
        qr_img_path = os.path.join(UPLOAD_FOLDER, f"qr_{uuid.uuid4()}.png")
        qr_img.save(qr_img_path, format="PNG")
        
        # Obtener las dimensiones del PDF original para usar el mismo pagesize
        page_size = letter  # Valor por defecto
        try:
            with open(input_pdf_path, 'rb') as file:
                reader = PdfReader(file)
                if len(reader.pages) > 0:
                    page = reader.pages[0]
                    mediabox = page.mediabox
                    page_width = float(mediabox.width)
                    page_height = float(mediabox.height)
                    page_size = (page_width, page_height)
                    logger.info(f"Usando dimensiones del PDF original: {page_width} x {page_height} puntos")
        except Exception as e:
            logger.warning(f"No se pudieron extraer dimensiones del PDF, us ando Letter: {str(e)}")
        
        # Crear un PDF temporal con el código QR usando las mismas dimensiones
        packet = BytesIO()
        can = canvas.Canvas(packet, pagesize=page_size)
        can.drawImage(qr_img_path, ex, ey, qr_size, qr_size, mask='auto')  # mask='auto' para respetar la transparencia
        can.save()
        
        # Mover al inicio del BytesIO
        packet.seek(0)
        
        # Leer el PDF original
        with open(input_pdf_path, "rb") as input_file:
            existing_pdf = PdfReader(input_file)
            output = PdfWriter()
            
            # Añadir el código QR a cada página
            for i in range(len(existing_pdf.pages)):
                page = existing_pdf.pages[i]

                # OPCIÓN 1: QR en la primera página (ACTUAL - ACTIVO)
                # Solo añadir el QR a la primera página
                if i == 0:
                    # Crear un nuevo PDF con el QR
                    watermark = PdfReader(packet)
                    page.merge_page(watermark.pages[0])
            
                # OPCIÓN 2: QR en la última página (COMENTADO - LISTO PARA ACTIVAR)
                # Descomenta las siguientes líneas y comenta la OPCIÓN 1 para usar esta funcionalidad
                # if i == len(existing_pdf.pages) - 1:  # Última página
                #     # Crear un nuevo PDF con el QR
                #     watermark = PdfReader(packet)
                #     page.merge_page(watermark.pages[0])
                
                # OPCIÓN 3: QR en la última página con posición personalizable (COMENTADO)
                # Esta opción permite cambiar fácilmente la posición del QR en la última página
                # Posiciones comunes (ajustar según las dimensiones del PDF):
                # - Esquina superior derecha: x=460, y=750
                # - Esquina inferior derecha: x=460, y=50
                # - Esquina inferior izquierda: x=50, y=50
                # - Centro inferior: x=280, y=50
                # if i == len(existing_pdf.pages) - 1:  # Última página
                #     # Crear un nuevo PDF con el QR en posición personalizada
                #     packet_custom = BytesIO()
                #     can_custom = canvas.Canvas(packet_custom, pagesize=page_size)  # Usar las mismas dimensiones
                #     # Cambiar las coordenadas x, y según la posición deseada:
                #     can_custom.drawImage(qr_img_path, x, y, width=qr_size, height=qr_size, mask='auto')  # Usar tamaño consistente
                #     can_custom.save()
                #     packet_custom.seek(0)
                #     watermark_custom = PdfReader(packet_custom)
                #     page.merge_page(watermark_custom.pages[0])
                
                output.add_page(page)
            
            # Guardar el resultado
            with open(output_pdf_path, "wb") as output_stream:
                output.write(output_stream)
        
        return True
    except Exception as e:
        logger.error(f"Error al añadir QR al PDF: {str(e)}")
        return False
    finally:
        # Eliminar la imagen temporal del QR
        if qr_img_path and os.path.exists(qr_img_path):
            try:
                os.remove(qr_img_path)
            except Exception as e:
                logger.warning(f"No se pudo eliminar la imagen temporal del QR: {str(e)}")

def create_blank_pdf_with_qr(qr_url, output_path, original_pdf_path=None):
    """
    Crea un PDF en blanco con un QR usando el template estático.
    Usa el archivo blank_template.pdf de la carpeta static y le estampa el QR
    en la misma posición que se usa en los certificados.
    """
    qr_img_path = None
    try:
        # Ruta al PDF template estático
        template_path = os.path.join('static', 'blank_template.pdf')
        
        # Verificar que el template existe
        if not os.path.exists(template_path):
            logger.error(f"No se encontró el template en: {template_path}")
            return False
        
        # Generar el código QR exactamente igual que en add_qr_to_pdf
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=0,
        )
        qr.add_data(qr_url)
        qr.make(fit=True)
        
        # Crear una imagen QR con fondo transparente (igual que en el certificado)
        qr_img = qr.make_image(fill_color="black", back_color="white")
        qr_img = qr_img.convert("RGBA")
        
        # Hacer que el fondo sea transparente (convertir el blanco a transparente)
        datas = qr_img.getdata()
        new_data = []
        for item in datas:
            # Si el pixel es blanco (255, 255, 255), hacerlo transparente
            if item[0] == 255 and item[1] == 255 and item[2] == 255:
                new_data.append((255, 255, 255, 0))  # RGBA con alpha=0 (transparente)
            else:
                new_data.append(item)
        
        qr_img.putdata(new_data)
        
        # Guardar la imagen temporal
        qr_img_path = os.path.join(UPLOAD_FOLDER, f"qr_blank_{uuid.uuid4()}.png")
        qr_img.save(qr_img_path, format="PNG")
        
        # Obtener las dimensiones del template para usar el mismo pagesize
        page_size = letter  # Valor por defecto
        try:
            with open(template_path, 'rb') as file:
                reader = PdfReader(file)
                if len(reader.pages) > 0:
                    page = reader.pages[0]
                    mediabox = page.mediabox
                    page_width = float(mediabox.width)
                    page_height = float(mediabox.height)
                    page_size = (page_width, page_height)
                    logger.info(f"Usando dimensiones del template: {page_width} x {page_height} puntos")
        except Exception as e:
            logger.warning(f"No se pudieron extraer dimensiones del template, usando Letter: {str(e)}")
        
        # Crear un PDF temporal con el código QR usando las mismas dimensiones
        packet = BytesIO()
        can = canvas.Canvas(packet, pagesize=page_size)
        can.drawImage(qr_img_path, ex, ey, qr_size, qr_size, mask='auto')  # mask='auto' para respetar la transparencia
        can.save()
        
        # Mover al inicio del BytesIO
        packet.seek(0)
        
        # Leer el PDF template
        with open(template_path, "rb") as template_file:
            template_pdf = PdfReader(template_file)
            output = PdfWriter()
            
            # Añadir el código QR a la primera página del template
            for i in range(len(template_pdf.pages)):
                page = template_pdf.pages[i]
                
                # Solo añadir el QR a la primera página (igual que en add_qr_to_pdf)
                if i == 0:
                    # Crear un nuevo PDF con el QR
                    watermark = PdfReader(packet)
                    page.merge_page(watermark.pages[0])
                
                output.add_page(page)
            
            # Guardar el resultado
            with open(output_path, "wb") as output_stream:
                output.write(output_stream)
        
        logger.info(f"PDF en blanco con QR creado exitosamente usando template: {output_path}")
        return True
                    
    except Exception as e:
        logger.exception(f"Error al crear PDF en blanco con QR: {str(e)}")
        return False
    finally:
        # Limpiar archivo temporal del QR
        if qr_img_path and os.path.exists(qr_img_path):
            try:
                os.remove(qr_img_path)
            except Exception as e:
                logger.warning(f"No se pudo eliminar QR temporal: {str(e)}")

def upload_to_backblaze(file_path, original_filename=None, folder="certificados"):
    """
    Sube un archivo a Backblaze B2 usando la API S3 compatible y devuelve la URL pública.
    Si el archivo es un PDF, añade un código QR antes de subirlo.
    """
    logger.info(f"Iniciando carga de archivo: {file_path} en carpeta: {folder}")
    
    # Obtener la extensión del archivo
    extension = os.path.splitext(file_path)[1].lower()
    
    # Asegurar que la extensión sea segura
    if not extension or len(extension) > 5:
        extension = ".pdf"
    
    # Usar el nombre original del archivo si está disponible, sino generar uno único
    if original_filename:
        # Eliminar la extensión del nombre original si existe
        base_name = os.path.splitext(original_filename)[0]
        # Limpiar el nombre para que sea seguro para URL
        safe_name = re.sub(r'[^a-zA-Z0-9]', '_', base_name)
        # Crear un nombre de archivo seguro con la extensión correcta
        unique_filename = f"{safe_name}{extension}"
    else:
        # Si no hay nombre original, generar un UUID
        unique_id = str(uuid.uuid4()).replace("-", "")
        unique_filename = f"{unique_id}{extension}"
    
    # Si se especificó una carpeta, usar una versión segura
    if folder:
        safe_folder = re.sub(r'[^a-zA-Z0-9]', '_', folder)
        file_key = f"{safe_folder}/{unique_filename}"
    else:
        file_key = unique_filename
    
    # Eliminar cualquier carácter especial o espacio
    file_key = re.sub(r'[^a-zA-Z0-9_./]', '_', file_key)
    # Asegurarse de que no haya espacios
    file_key = file_key.replace(' ', '_')
    logger.debug(f"Nombre de archivo generado: {file_key}")
    
    pdf_with_qr_path = None
    try:
        # Obtener cliente S3
        s3_client = get_s3_client()
        if not s3_client:
            return None, "Error al conectar con Backblaze B2"
        
        # Determinar el tipo de contenido basado en la extensión
        content_type = "application/pdf"
        if extension.lower() == '.jpg' or extension.lower() == '.jpeg':
            content_type = "image/jpeg"
        elif extension.lower() == '.png':
            content_type = "image/png"
        
        # Generar la URL pública anticipadamente para el código QR
        public_url = f"{B2_ENDPOINT}/{B2_BUCKET_NAME}/{file_key}"
        # Si es un PDF, añadir el código QR
        upload_file_path = file_path  # Por defecto, usar el archivo original
        if extension.lower() == '.pdf':
            # Crear un archivo temporal para el PDF con QR usando el mismo nombre para mantener consistencia
            pdf_with_qr_path = os.path.join(UPLOAD_FOLDER, f"qr_{unique_filename}")
            
            # Añadir el código QR al PDF
            qr_added = add_qr_to_pdf(file_path, pdf_with_qr_path, public_url)
            
            if qr_added:
                # Usar el nuevo archivo con QR para subir
                upload_file_path = pdf_with_qr_path
                logger.debug(f"QR añadido al PDF exitosamente: {pdf_with_qr_path}")
            else:
                # Si hubo un error al añadir el QR, usar el archivo original
                logger.warning("No se pudo añadir el QR al PDF, usando archivo original")
        
        # Pequeño retraso para asegurar que el archivo esté listo
        time.sleep(0.2)
        
        # Subir el archivo
        with open(upload_file_path, 'rb') as file_data:
            s3_client.upload_fileobj(
                file_data, 
                B2_BUCKET_NAME, 
                file_key,
                ExtraArgs={
                    'ContentType': content_type
                }
            )
        
        invalidate_files_cache()
        logger.debug("Archivo subido exitosamente")
        logger.info(f"URL pública generada: {public_url}")
        
        return public_url, None
    
    except Exception as e:
        error_msg = f"Error al subir a Backblaze B2: {str(e)}"
        logger.exception(error_msg)
        return None, error_msg
    finally:
        # Eliminar el archivo temporal con QR si existe
        if pdf_with_qr_path and os.path.exists(pdf_with_qr_path) and pdf_with_qr_path != file_path:
            try:
                # Pequeño retraso antes de intentar eliminar
                time.sleep(0.2)
                os.remove(pdf_with_qr_path)
                logger.debug(f"Archivo temporal con QR eliminado: {pdf_with_qr_path}")
            except Exception as e:
                logger.warning(f"No se pudo eliminar el archivo temporal con QR: {str(e)}")

def list_files_in_bucket(prefix=None):
    """
    Lista todos los archivos en el bucket de Backblaze B2.
    Si se proporciona un prefijo, solo muestra los archivos que comienzan con ese prefijo.
    El listado completo (sin prefijo) se guarda en caché durante FILES_CACHE_TTL segundos.
    """
    if not prefix:
        with _files_cache_lock:
            if _files_cache['files'] is not None and time.time() - _files_cache['timestamp'] < FILES_CACHE_TTL:
                return _files_cache['files'], None

    try:
        # Obtener cliente S3
        s3_client = get_s3_client()
        if not s3_client:
            return None, "Error al conectar con Backblaze B2"

        # Parámetros para listar objetos
        params = {'Bucket': B2_BUCKET_NAME}
        if prefix:
            params['Prefix'] = prefix

        # Listar objetos recorriendo todas las páginas (S3 devuelve máximo 1000 por llamada)
        paginator = s3_client.get_paginator('list_objects_v2')

        files = []
        for response in paginator.paginate(**params):
            for obj in response.get('Contents', []):
                # Usar solo la información básica de list_objects_v2 sin head_object
                file_key = obj['Key']
                if is_internal_key(file_key):
                    continue  # archivos del propio sistema: no son del cliente

                files.append({
                    'name': file_key,
                    'id': obj['ETag'].strip('"'),
                    'size': obj['Size'],
                    'upload_timestamp': int(obj['LastModified'].timestamp() * 1000),  # Convertir a milisegundos
                    'url': f"{B2_ENDPOINT}/{B2_BUCKET_NAME}/{file_key}"
                })

        if not prefix:
            with _files_cache_lock:
                _files_cache['files'] = files
                _files_cache['timestamp'] = time.time()

        return files, None
    except Exception as e:
        error_msg = f"Error al listar archivos: {str(e)}"
        logger.exception(error_msg)
        return None, error_msg

def get_folders_structure():
    """
    Obtiene la estructura de carpetas basada en los archivos existentes en el bucket.
    Retorna un diccionario con carpetas y sus archivos.
    """
    try:
        files, error = list_files_in_bucket()
        if error:
            return None, error
        
        folders = {}
        
        for file in files:
            file_path = file['name']
            
            # Separar la ruta en partes
            path_parts = file_path.split('/')
            
            if len(path_parts) > 1:
                # Archivo está en una carpeta
                folder_path = '/'.join(path_parts[:-1])
                filename = path_parts[-1]
                
                # Crear la carpeta aunque esté vacía
                if folder_path not in folders:
                    folders[folder_path] = {
                        'name': folder_path,
                        'files': [],
                        'subfolders': set()
                    }
                
                # Filtrar archivos .folder_placeholder pero mantener la carpeta
                if filename == '.folder_placeholder':
                    continue
                
                # Añadir archivo a la carpeta
                file_copy = file.copy()
                file_copy['filename'] = filename
                folders[folder_path]['files'].append(file_copy)
                
                # Procesar subcarpetas
                folder_parts = folder_path.split('/')
                for i in range(len(folder_parts)):
                    parent_path = '/'.join(folder_parts[:i+1])
                    if parent_path not in folders:
                        folders[parent_path] = {
                            'name': parent_path,
                            'files': [],
                            'subfolders': set()
                        }
                    
                    if i > 0:
                        parent_parent = '/'.join(folder_parts[:i])
                        folders[parent_parent]['subfolders'].add(parent_path)
            else:
                # Archivo en la raíz
                filename = file_path
                
                # Filtrar archivos .folder_placeholder
                if filename == '.folder_placeholder':
                    continue
                
                if 'root' not in folders:
                    folders['root'] = {
                        'name': 'root',
                        'files': [],
                        'subfolders': set()
                    }
                file_copy = file.copy()
                file_copy['filename'] = file_path
                folders['root']['files'].append(file_copy)
        
        # Convertir sets a listas para JSON serialization
        for folder in folders.values():
            folder['subfolders'] = list(folder['subfolders'])
        
        return folders, None
    except Exception as e:
        error_msg = f"Error al obtener estructura de carpetas: {str(e)}"
        logger.exception(error_msg)
        return None, error_msg

def create_folder(folder_path):
    """
    Crea una carpeta virtual en Backblaze B2 subiendo un archivo placeholder.
    """
    try:
        # Limpiar y validar el nombre de la carpeta
        folder_path = folder_path.strip()
        if not folder_path:
            return False, "El nombre de la carpeta no puede estar vacío"
        
        # Limpiar caracteres especiales
        folder_path = re.sub(r'[^a-zA-Z0-9_\-/]', '_', folder_path)
        
        # Asegurar que no termine con /
        folder_path = folder_path.rstrip('/')

        if is_internal_key(folder_path):
            return False, "Los nombres que empiezan con guion bajo están reservados para el sistema"
        
        # Obtener cliente S3
        s3_client = get_s3_client()
        if not s3_client:
            return False, "Error al conectar con Backblaze B2"
        
        # Crear un archivo placeholder para la carpeta
        placeholder_key = f"{folder_path}/.folder_placeholder"
        
        # Verificar si la carpeta ya existe
        try:
            s3_client.head_object(Bucket=B2_BUCKET_NAME, Key=placeholder_key)
            return False, "La carpeta ya existe"
        except:
            pass  # La carpeta no existe, podemos crearla
        
        # Subir el archivo placeholder
        s3_client.put_object(
            Bucket=B2_BUCKET_NAME,
            Key=placeholder_key,
            Body=b'',
            ContentType='text/plain'
        )

        invalidate_files_cache()
        logger.info(f"Carpeta creada: {folder_path}")
        return True, None
        
    except Exception as e:
        error_msg = f"Error al crear carpeta: {str(e)}"
        logger.exception(error_msg)
        return False, error_msg

def delete_folder(folder_path):
    """
    Elimina una carpeta y todos sus archivos de Backblaze B2.
    Devuelve (True, cantidad_eliminada) o (False, mensaje_de_error).
    """
    folder_path = clean_path(folder_path)
    if not folder_path or folder_path == 'root':
        return False, "Ruta de carpeta no válida"
    if is_internal_key(folder_path):
        return False, "Esa carpeta es del sistema y no se puede eliminar desde aquí"

    try:
        # Obtener cliente S3
        s3_client = get_s3_client()
        if not s3_client:
            return False, "Error al conectar con Backblaze B2"

        # Listar y eliminar por páginas (S3 lista y elimina como máximo 1000 por llamada)
        paginator = s3_client.get_paginator('list_objects_v2')
        deleted = 0

        for response in paginator.paginate(Bucket=B2_BUCKET_NAME, Prefix=f"{folder_path}/"):
            objects_to_delete = [{'Key': obj['Key']} for obj in response.get('Contents', [])]
            if not objects_to_delete:
                continue
            result = s3_client.delete_objects(
                Bucket=B2_BUCKET_NAME,
                Delete={'Objects': objects_to_delete, 'Quiet': False}
            )
            errors = result.get('Errors') or []
            if errors:
                # La API puede responder 200 y aun así fallar por archivo: no darlo por bueno
                logger.error(f"Errores al eliminar en {folder_path}: {errors[:3]}")
                return False, f"No se pudieron eliminar {len(errors)} archivo(s): {errors[0].get('Message', 'error desconocido')}"
            deleted += len(result.get('Deleted') or objects_to_delete)

        if not deleted:
            return False, "La carpeta no existe o está vacía"

        invalidate_files_cache()
        logger.warning(f"Carpeta eliminada: {folder_path} ({deleted} archivos)")
        return True, deleted

    except Exception as e:
        error_msg = f"Error al eliminar carpeta: {str(e)}"
        logger.exception(error_msg)
        return False, error_msg

def move_file(old_path, new_path):
    """
    Mueve un archivo de una ubicación a otra en Backblaze B2.
    """
    old_path = clean_path(old_path)
    new_path = clean_path(new_path)
    if not old_path or not new_path:
        return False, "Ruta no válida"
    if is_internal_key(old_path) or is_internal_key(new_path):
        return False, "Los archivos del sistema no se pueden mover desde aquí"
    if old_path == new_path:
        # Backblaze acepta copiar un archivo sobre sí mismo y el borrado del
        # original que sigue lo ocultaba: el archivo desaparecía sin ningún error.
        return False, "El archivo ya está en esa carpeta"

    try:
        # Obtener cliente S3
        s3_client = get_s3_client()
        if not s3_client:
            return False, "Error al conectar con Backblaze B2"

        # No pisar en silencio un archivo que ya existe con ese nombre en el destino
        try:
            s3_client.head_object(Bucket=B2_BUCKET_NAME, Key=new_path)
            return False, "Ya existe un archivo con ese nombre en la carpeta de destino"
        except ClientError as error:
            if error.response.get('Error', {}).get('Code') not in ('404', 'NoSuchKey', 'NotFound'):
                raise

        # Copiar el archivo a la nueva ubicación
        copy_source = {'Bucket': B2_BUCKET_NAME, 'Key': old_path}
        s3_client.copy_object(
            CopySource=copy_source,
            Bucket=B2_BUCKET_NAME,
            Key=new_path
        )

        # Solo se elimina el original si la copia realmente quedó en su lugar
        s3_client.head_object(Bucket=B2_BUCKET_NAME, Key=new_path)

        # Eliminar el archivo original
        s3_client.delete_object(
            Bucket=B2_BUCKET_NAME,
            Key=old_path
        )

        invalidate_files_cache()
        logger.info(f"Archivo movido de {old_path} a {new_path}")
        return True, None

    except Exception as e:
        error_msg = f"Error al mover archivo: {str(e)}"
        logger.exception(error_msg)
        return False, error_msg

def delete_file(file_name):
    """
    Elimina un archivo del bucket de Backblaze B2.
    """
    file_name = clean_path(file_name)
    if not file_name or file_name.endswith('/'):
        return False, "Ruta de archivo no válida"
    if is_internal_key(file_name):
        return False, "Los archivos del sistema no se pueden eliminar desde aquí"

    try:
        # Obtener cliente S3
        s3_client = get_s3_client()
        if not s3_client:
            return False, "Error al conectar con Backblaze B2"

        # Eliminar el objeto
        s3_client.delete_object(
            Bucket=B2_BUCKET_NAME,
            Key=file_name
        )

        invalidate_files_cache()
        logger.warning(f"Archivo {file_name} eliminado exitosamente")
        return True, None

    except Exception as e:
        error_msg = f"Error al eliminar archivo: {str(e)}"
        logger.exception(error_msg)
        return False, error_msg

@app.route('/')
def index():
    return render_template('index.html')

def merge_pdfs(pdf_paths, output_path):
    """
    Combina múltiples archivos PDF en uno solo.
    
    Args:
        pdf_paths: Lista de rutas a los archivos PDF a combinar
        output_path: Ruta donde se guardará el PDF combinado
    
    Returns:
        bool: True si la combinación fue exitosa, False en caso contrario
    """
    try:
        pdf_writer = PdfWriter()
        
        for pdf_path in pdf_paths:
            try:
                with open(pdf_path, 'rb') as pdf_file:
                    pdf_reader = PdfReader(pdf_file)
                    
                    # Verificar que el PDF no esté corrupto
                    if len(pdf_reader.pages) == 0:
                        logger.warning(f"PDF vacío o corrupto: {pdf_path}")
                        continue
                    
                    # Agregar todas las páginas del PDF actual
                    for page_num in range(len(pdf_reader.pages)):
                        page = pdf_reader.pages[page_num]
                        pdf_writer.add_page(page)
                    
                    logger.info(f"PDF agregado exitosamente: {pdf_path} ({len(pdf_reader.pages)} páginas)")
                    
            except (PdfReadError, Exception) as e:
                logger.error(f"Error al leer PDF {pdf_path}: {str(e)}")
                continue
        
        # Verificar que tengamos al menos una página
        if len(pdf_writer.pages) == 0:
            logger.error("No se pudieron agregar páginas de ningún PDF")
            return False
        
        # Escribir el PDF combinado
        with open(output_path, 'wb') as output_file:
            pdf_writer.write(output_file)
        
        logger.info(f"PDFs combinados exitosamente en: {output_path} ({len(pdf_writer.pages)} páginas totales)")
        return True
        
    except Exception as e:
        logger.error(f"Error al combinar PDFs: {str(e)}")
        return False

@app.route('/upload', methods=['POST'])
def upload_file():
    logger.info("Solicitud de carga de archivo recibida")
    
    # Verificar si se enviaron archivos
    if 'files' not in request.files:
        logger.warning("No se seleccionaron archivos")
        flash('No se seleccionaron archivos', 'error')
        return redirect(url_for('index'))
    
    files = request.files.getlist('files')
    
    # Filtrar archivos vacíos
    valid_files = [f for f in files if f.filename != '']
    
    if not valid_files:
        logger.warning("No se seleccionaron archivos válidos")
        flash('No se seleccionaron archivos válidos', 'error')
        return redirect(url_for('index'))
    
    # Obtener la carpeta de destino del formulario
    # La carpeta se elige siempre a propósito. Antes, si no se elegía, el archivo
    # caía en una carpeta 'certificados' en minúsculas creada por defecto.
    target_folder = clean_path(request.form.get('target_folder', ''))
    if not target_folder or target_folder == 'root' or is_internal_key(target_folder):
        flash('Elige la carpeta de destino antes de subir el archivo', 'error')
        return redirect(url_for('index'))
    
    # Obtener el índice del archivo que debe tener el QR
    qr_file_index = int(request.form.get('qr_file_index', 0))
    logger.info(f"Índice del archivo para QR: {qr_file_index}")
    
    temp_files = []
    final_pdf_path = None
    
    try:
        logger.info(f"Procesando {len(valid_files)} archivo(s)")
        
        # Reorganizar archivos para que el archivo con QR esté primero
        if len(valid_files) > 1 and 0 <= qr_file_index < len(valid_files):
            # Mover el archivo seleccionado para QR al inicio
            qr_file = valid_files.pop(qr_file_index)
            valid_files.insert(0, qr_file)
            logger.info(f"Archivo reorganizado: '{qr_file.filename}' movido a la primera posición para QR")
        
        # Guardar todos los archivos temporalmente (ya reorganizados)
        for i, file in enumerate(valid_files):
            temp_filename = f"{uuid.uuid4()}_{i}_{file.filename}"
            temp_filepath = os.path.join(app.config['UPLOAD_FOLDER'], temp_filename)
            file.save(temp_filepath)
            temp_files.append(temp_filepath)
            logger.info(f"Archivo {i+1} guardado temporalmente: {temp_filepath} ({'CON QR' if i == 0 else 'sin QR'})")
        
        # Si hay múltiples archivos, combinarlos
        if len(valid_files) > 1:
            # Crear nombre para el archivo combinado
            first_filename = valid_files[0].filename
            base_name = os.path.splitext(first_filename)[0]
            combined_filename = f"{base_name}_combinado.pdf"
            final_pdf_path = os.path.join(app.config['UPLOAD_FOLDER'], f"combined_{uuid.uuid4()}.pdf")
            
            # Combinar los PDFs
            if merge_pdfs(temp_files, final_pdf_path):
                logger.info(f"PDFs combinados exitosamente en: {final_pdf_path}")
                original_filename = combined_filename
            else:
                logger.error("Error al combinar PDFs")
                flash('Error al combinar los archivos PDF', 'error')
                return redirect(url_for('index'))
        else:
            # Solo un archivo, usar directamente
            final_pdf_path = temp_files[0]
            original_filename = valid_files[0].filename
        
        logger.info(f"Archivo final para subir: {final_pdf_path}")
        logger.info(f"Nombre original del archivo: {original_filename}")
        logger.info(f"Carpeta de destino: {target_folder}")
        
        # Subir a Backblaze B2 con el nombre original y carpeta especificada
        cloud_url, error = upload_to_backblaze(final_pdf_path, original_filename=original_filename, folder=target_folder)
        
        if cloud_url:
            # Crear PDF en blanco con QR ANTES de eliminar los archivos temporales
            # para que create_blank_pdf_with_qr pueda acceder al archivo original
            blank_pdf_filename = f"blank_{os.path.splitext(original_filename)[0]}.pdf"
            blank_pdf_path = os.path.join(app.config['UPLOAD_FOLDER'], blank_pdf_filename)
            
            # Generar PDF en blanco con QR usando las dimensiones exactas del PDF final
            blank_pdf_created = create_blank_pdf_with_qr(cloud_url, blank_pdf_path, final_pdf_path)
            
            # Pequeño retraso para asegurar que los archivos no estén en uso
            time.sleep(0.5)
            
            # Limpiar todos los archivos temporales
            for temp_file in temp_files:
                if os.path.exists(temp_file):
                    try:
                        os.remove(temp_file)
                        logger.debug(f"Archivo temporal eliminado: {temp_file}")
                    except Exception as e:
                        logger.warning(f"No se pudo eliminar el archivo temporal {temp_file}: {str(e)}")
            
            # Si se creó un archivo combinado separado, también eliminarlo
            if len(valid_files) > 1 and final_pdf_path and os.path.exists(final_pdf_path):
                try:
                    os.remove(final_pdf_path)
                    logger.debug(f"Archivo combinado temporal eliminado: {final_pdf_path}")
                except Exception as e:
                    logger.warning(f"No se pudo eliminar el archivo combinado temporal: {str(e)}")
            
            if blank_pdf_created:
                logger.info(f"PDF en blanco creado localmente: {blank_pdf_path}")
            else:
                logger.error("Error al crear PDF en blanco con QR")
                blank_pdf_filename = None
            
            files_count = len(valid_files)
            success_message = f'¡{files_count} archivo(s) combinado(s) y subido(s) con éxito!' if files_count > 1 else '¡Archivo subido con éxito!'
            logger.info(f"Archivos procesados exitosamente: {files_count} archivo(s)")
            flash(success_message, 'success')
            return render_template('success.html', url=cloud_url, filename=original_filename, blank_pdf=blank_pdf_filename if blank_pdf_created else None)
        else:
            logger.error(f"Error al subir el archivo: {error}")
            flash(f'Error al subir el archivo: {error}', 'error')
            return redirect(url_for('index'))
    except Exception as e:
        logger.exception(f"Error en el proceso de carga: {str(e)}")
        flash(f'Error en el proceso de carga: {str(e)}', 'error')
        return redirect(url_for('index'))
    finally:
        # Asegurarse de que todos los archivos temporales se eliminen si ocurre una excepción
        for temp_file in temp_files:
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                    logger.debug(f"Archivo temporal eliminado en finally: {temp_file}")
                except Exception:
                    # Si no se puede eliminar, simplemente lo registramos
                    pass
        
        # También limpiar el archivo combinado si existe
        if final_pdf_path and len(temp_files) > 1 and os.path.exists(final_pdf_path):
            try:
                os.remove(final_pdf_path)
                logger.debug(f"Archivo combinado eliminado en finally: {final_pdf_path}")
            except Exception:
                pass

@app.route('/files')
@app.route('/files/<path:folder_path>')
def list_files(folder_path=None):
    """
    Muestra una lista de archivos organizados por carpetas.
    Si se especifica folder_path, muestra solo esa carpeta.
    """
    folders, error = get_folders_structure()
    
    if error:
        flash(f'Error al listar archivos: {error}', 'error')
        return redirect(url_for('index'))
    
    # Si se especifica una carpeta, filtrar
    current_folder = None
    if folder_path:
        current_folder = folders.get(folder_path)
        if not current_folder:
            flash('Carpeta no encontrada', 'error')
            return redirect(url_for('list_files'))
    
    return render_template('files.html', 
                         folders=folders, 
                         current_folder=current_folder,
                         current_path=folder_path)

@app.route('/delete/<path:file_name>', methods=['POST'])
def delete_file_route(file_name):
    """
    Elimina un archivo del bucket. Solo por POST: una dirección que borra al
    visitarla la puede activar cualquier robot, escáner o precarga del navegador.
    """
    logger.warning(f"Solicitud para eliminar archivo: {file_name} | {request_origin()}")

    success, error = delete_file(file_name)
    if success:
        return jsonify({'success': True, 'message': 'Archivo eliminado con éxito'})
    return jsonify({'success': False, 'error': error}), 400

@app.route('/download_blank/<filename>')
def download_blank_pdf(filename):
    """
    Descarga el PDF en blanco con QR.
    """
    try:
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        if os.path.exists(file_path):
            return send_file(file_path, as_attachment=True, download_name=filename)
        else:
            flash('Archivo no encontrado', 'error')
            return redirect(url_for('index'))
    except Exception as e:
        logger.exception(f"Error al descargar PDF en blanco {filename}: {str(e)}")
        flash('Error al descargar archivo', 'error')
        return redirect(url_for('index'))

@app.route('/download_qr/<path:file_name>')
def download_qr(file_name):
    """
    Genera y descarga solo el código QR de un archivo específico.
    """
    try:
        # Buscar el archivo en la lista de archivos del bucket
        files_data, error = list_files_in_bucket()
        if error or not files_data:
            flash('No se pudieron obtener los archivos', 'error')
            return redirect(url_for('list_files'))
        
        # Buscar el archivo específico
        target_file = None
        for file_info in files_data:
            if file_info['name'] == file_name:
                target_file = file_info
                break
        
        if not target_file:
            flash('Archivo no encontrado', 'error')
            return redirect(url_for('list_files'))
        
        # Generar el código QR
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=0,
        )
        qr.add_data(target_file['url'])
        qr.make(fit=True)
        
        # Crear imagen QR
        qr_img = qr.make_image(fill_color="black", back_color="white")
        
        # Guardar temporalmente
        # Reemplazar barras por guiones bajos para evitar problemas de directorio
        safe_filename = os.path.splitext(file_name)[0].replace('/', '_').replace('\\', '_')
        qr_filename = f"qr_{safe_filename}.png"
        qr_path = os.path.join(app.config['UPLOAD_FOLDER'], qr_filename)
        qr_img.save(qr_path, format="PNG")
        
        # Enviar archivo y programar eliminación
        def remove_file():
            try:
                if os.path.exists(qr_path):
                    os.remove(qr_path)
            except:
                pass
        
        # Programar eliminación después de 5 segundos
        import threading
        timer = threading.Timer(5.0, remove_file)
        timer.start()
        
        return send_file(qr_path, as_attachment=True, download_name=qr_filename)
        
    except Exception as e:
        logger.exception(f"Error al generar QR para {file_name}: {str(e)}")
        flash('Error al generar código QR', 'error')
        return redirect(url_for('list_files'))

@app.route('/download_blank_with_qr/<path:file_name>')
def download_blank_with_qr(file_name):
    """
    Genera y descarga un PDF en blanco con el QR del archivo específico.
    """
    try:
        # Buscar el archivo en la lista de archivos del bucket
        files_data, error = list_files_in_bucket()
        if error or not files_data:
            flash('No se pudieron obtener los archivos', 'error')
            return redirect(url_for('list_files'))
        
        # Buscar el archivo específico
        target_file = None
        for file_info in files_data:
            if file_info['name'] == file_name:
                target_file = file_info
                break
        
        if not target_file:
            flash('Archivo no encontrado', 'error')
            return redirect(url_for('list_files'))
        
        # Crear PDF en blanco con QR
        # Reemplazar barras por guiones bajos para evitar problemas de directorio
        safe_filename = os.path.splitext(file_name)[0].replace('/', '_').replace('\\', '_')
        blank_filename = f"blank_qr_{safe_filename}.pdf"
        blank_path = os.path.join(app.config['UPLOAD_FOLDER'], blank_filename)
        
        # Usar la función existente para crear el PDF en blanco con QR
        success = create_blank_pdf_with_qr(target_file['url'], blank_path)
        
        if success and os.path.exists(blank_path):
            # Programar eliminación del archivo temporal
            def remove_file():
                try:
                    if os.path.exists(blank_path):
                        os.remove(blank_path)
                except:
                    pass
            
            import threading
            timer = threading.Timer(10.0, remove_file)
            timer.start()
            
            return send_file(blank_path, as_attachment=True, download_name=blank_filename)
        else:
            flash('Error al crear PDF en blanco con QR', 'error')
            return redirect(url_for('list_files'))
        
    except Exception as e:
        logger.exception(f"Error al crear PDF en blanco con QR para {file_name}: {str(e)}")
        flash('Error al crear PDF en blanco con QR', 'error')
        return redirect(url_for('list_files'))

@app.route('/create_folder', methods=['POST'])
def create_folder_route():
    """
    Crea una nueva carpeta.
    """
    from flask import jsonify
    
    folder_name = request.form.get('folder_name', '').strip()
    parent_folder = request.form.get('parent_folder', '').strip()
    
    if not folder_name:
        # Verificar si es una petición AJAX
        if request.headers.get('Content-Type') == 'application/x-www-form-urlencoded' and 'XMLHttpRequest' in str(request.headers.get('User-Agent', '')):
            return jsonify({'success': False, 'error': 'El nombre de la carpeta no puede estar vacío'}), 400
        flash('El nombre de la carpeta no puede estar vacío', 'error')
        return redirect(url_for('list_files'))
    
    # Construir la ruta completa de la carpeta
    if parent_folder and parent_folder != 'root':
        folder_path = f"{parent_folder}/{folder_name}"
    else:
        folder_path = folder_name
    
    success, error = create_folder(folder_path)
    
    # Verificar si es una petición AJAX (fetch)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or 'fetch' in str(request.headers.get('User-Agent', '')):
        if success:
            return jsonify({'success': True, 'message': f'Carpeta "{folder_name}" creada exitosamente'})
        else:
            return jsonify({'success': False, 'error': error}), 400
    
    # Respuesta tradicional para formularios HTML
    if success:
        flash(f'Carpeta "{folder_name}" creada exitosamente', 'success')
    else:
        flash(f'Error al crear carpeta: {error}', 'error')
    
    # Redirigir a la carpeta padre o a la lista principal
    if parent_folder and parent_folder != 'root':
        return redirect(url_for('list_files', folder_path=parent_folder))
    else:
        return redirect(url_for('list_files'))

@app.route('/delete_folder/<path:folder_path>', methods=['POST'])
def delete_folder_route(folder_path):
    """
    Elimina una carpeta y todos sus archivos. Solo por POST y, además, hay que
    escribir el nombre exacto de la carpeta: un clic (o un pedido suelto) no basta.
    """
    logger.warning(f"Solicitud para eliminar carpeta: {folder_path} | {request_origin()}")

    if (request.form.get('confirm_name') or '').strip() != clean_path(folder_path):
        return jsonify({'success': False, 'error': 'Hay que escribir el nombre exacto de la carpeta para confirmar'}), 400

    success, result = delete_folder(folder_path)
    if success:
        flash(f'Carpeta eliminada exitosamente ({result} archivos)', 'success')
        return jsonify({'success': True, 'deleted': result})
    return jsonify({'success': False, 'error': result}), 400

@app.route('/move_file', methods=['POST'])
def move_file_route():
    """
    Mueve un archivo de una carpeta a otra.
    """
    old_path = request.form.get('old_path')
    new_folder = request.form.get('new_folder', '').strip()
    
    if not old_path:
        flash('Archivo no especificado', 'error')
        return redirect(url_for('list_files'))
    
    # Extraer el nombre del archivo
    filename = old_path.split('/')[-1]
    
    # Construir la nueva ruta
    if new_folder and new_folder != 'root':
        new_path = f"{new_folder}/{filename}"
    else:
        new_path = filename
    
    success, error = move_file(old_path, new_path)
    
    if success:
        flash('Archivo movido exitosamente', 'success')
    else:
        flash(f'Error al mover archivo: {error}', 'error')
    
    return redirect(url_for('list_files'))

@app.route('/api/folders')
def api_get_folders():
    """
    API endpoint para obtener la lista de carpetas (para AJAX).
    """
    from flask import jsonify
    
    folders, error = get_folders_structure()
    
    if error:
        return jsonify({'error': error}), 500
    
    # Devolver la estructura completa de carpetas para que el JavaScript pueda procesarla
    return jsonify({'folders': folders})

def format_file_size(size):
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{round(size / 1024, 1)} KB"
    return f"{round(size / 1024 / 1024, 1)} MB"

@app.route('/api/files')
def api_list_files():
    """
    API endpoint paginado para el explorador de archivos (carga por demanda).
    Parámetros: folder, q (búsqueda), sort (date|name), dir (asc|desc), page u offset.
    """
    from flask import jsonify

    folder_path = request.args.get('folder', '').strip()
    search_term = request.args.get('q', '').strip().lower()
    sort_type = request.args.get('sort', 'date')
    sort_direction = request.args.get('dir', 'desc')
    try:
        page = max(int(request.args.get('page', 1)), 1)
    except ValueError:
        page = 1
    # offset (cuántas filas ya tiene el navegador) manda sobre page: así, si se
    # eliminó una fila, la siguiente carga no salta ningún archivo.
    try:
        offset = max(int(request.args['offset']), 0) if 'offset' in request.args else None
    except ValueError:
        offset = None

    folders, error = get_folders_structure()
    if error:
        return jsonify({'error': error}), 500

    if folder_path:
        folder = folders.get(folder_path)
        if not folder:
            return jsonify({'error': 'Carpeta no encontrada'}), 404
        files = list(folder['files'])
    else:
        files = [file for folder in folders.values() for file in folder['files']]

    if search_term:
        files = [file for file in files if search_term in file['filename'].lower()]

    reverse = sort_direction == 'desc'
    if sort_type == 'name':
        files.sort(key=lambda file: file['filename'].lower(), reverse=reverse)
    else:
        files.sort(key=lambda file: file['upload_timestamp'], reverse=reverse)

    total = len(files)
    start = offset if offset is not None else (page - 1) * FILES_PER_PAGE
    page_files = files[start:start + FILES_PER_PAGE]

    return jsonify({
        'files': [{
            'name': file['name'],
            'filename': file['filename'],
            'folder': '/'.join(file['name'].split('/')[:-1]),
            'size': format_file_size(file['size']),
            'date': format_datetime(subtract_seconds(file['upload_timestamp'], 18000)),
            'url': file['url'],
            'qr_url': url_for('download_qr', file_name=file['name']),
            'blank_url': url_for('download_blank_with_qr', file_name=file['name']),
            'delete_url': url_for('delete_file_route', file_name=file['name'])
        } for file in page_files],
        'page': page,
        'total': total,
        'has_more': start + FILES_PER_PAGE < total
    })

if __name__ == '__main__':
    logger.info("Iniciando la aplicación Flask")
    port = int(os.environ.get('PORT', 8080))
    app.run(debug=False, host='0.0.0.0', port=port)