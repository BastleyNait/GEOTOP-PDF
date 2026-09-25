# GEOTOP Flask Uploader

Aplicación Flask para subir y gestionar archivos PDF con códigos QR en Backblaze B2.

## Despliegue en Render

### Pasos para desplegar:

1. **Subir el código a GitHub:**
   - Crear un repositorio en GitHub
   - Subir todos los archivos del proyecto
   - **IMPORTANTE:** No subir el archivo `.env` (ya está en .gitignore)

2. **Configurar en Render:**
   - Ir a [render.com](https://render.com)
   - Conectar tu cuenta de GitHub
   - Crear un nuevo "Web Service"
   - Seleccionar tu repositorio
   - Render detectará automáticamente que es una aplicación Python

3. **Variables de entorno en Render:**
   Configurar las siguientes variables de entorno en el dashboard de Render:
   ```
   B2_ACCESS_KEY_ID=tu_access_key_id
   B2_SECRET_ACCESS_KEY=tu_secret_access_key
   B2_BUCKET_NAME=GEOTOP-1
   B2_ENDPOINT=https://s3.us-east-005.backblazeb2.com
   B2_REGION=us-east-005
   FLASK_SECRET_KEY=tu_clave_secreta_segura
   ```

4. **Configuración automática:**
   - Render usará el `Procfile` para saber cómo ejecutar la app
   - Instalará las dependencias desde `requirements.txt`
   - Usará Python 3.8.18 según `runtime.txt`

### Archivos importantes para el despliegue:

- `Procfile`: Define cómo ejecutar la aplicación
- `requirements.txt`: Lista de dependencias
- `runtime.txt`: Versión de Python
- `render.yaml`: Configuración específica de Render
- `.gitignore`: Archivos a ignorar en el repositorio

### Notas:

- La aplicación se ejecutará en el puerto que Render asigne automáticamente
- El modo debug está deshabilitado para producción
- Asegúrate de configurar todas las variables de entorno antes del despliegue

## Eliminaciones seguras

En Backblaze, eliminar un archivo no lo destruye: le pone una marca de "oculto"
y la versión anterior sigue guardada. Aun así, la aplicación protege lo siguiente:

- **Solo por POST.** `/delete/...` y `/delete_folder/...` ya no borran al visitarlos
  (antes eran direcciones GET: cualquier robot, escáner o precarga del navegador
  podía activarlas). Responden 405.
- **Confirmación.** Un archivo pide confirmar en un cuadro; una carpeta pide
  escribir su nombre exacto (el servidor lo vuelve a comprobar).
- **Archivos del sistema protegidos.** Todo lo que empieza con `_` (`_registro`,
  `_usuarios`, `_actividad`, `_config`...) no se muestra, no se mueve y no se elimina.
- **Mover no pisa ni borra.** Mover un archivo a la carpeta donde ya está (o donde ya
  existe otro con ese nombre) se rechaza; antes el archivo desaparecía sin error.
- **Carpeta de destino obligatoria** al subir: ya no hay una carpeta `certificados`
  por defecto.
- Cada eliminación deja en el log la IP y el agente de quien la pidió.

### Acceso con contraseña (opcional)

La aplicación no tiene inicio de sesión. Para exigir usuario y contraseña a *todo*
(incluidos robots y escáneres), define en el servicio:

```
APP_USER=geotop
APP_PASSWORD=una-contraseña-larga
```

Si `APP_PASSWORD` no está definida, todo funciona como antes. Los códigos QR ya
impresos apuntan directo al bucket, así que no dependen de este acceso.

### Restaurar archivos ocultos

```bash
python scripts/restaurar_ocultos.py                      # ver qué está oculto (no cambia nada)
python scripts/restaurar_ocultos.py --desde 2026-09-24 --hasta 2026-09-25
python scripts/restaurar_ocultos.py --carpeta ESTACIONES_TOTALES --aplicar
```

### Pruebas

```bash
python -m unittest tests.test_eliminacion_segura -v
```
No usan Backblaze: un bucket falso en memoria imita su comportamiento.
