# De sistema a la medida a producto vendible

Esta rama (`saas-multiempresa`) convierte el gestor de certificados de GEOTOP en un
sistema que se puede ofrecer a otras empresas del rubro, con firma digital y sin
depender de un servidor propio.

---

## 1. El cambio de fondo: de tres pasadas a una

**Cómo era el proceso:**

1. Se imprime el certificado con todos los datos.
2. Se firma a mano, se le pone el sello y los stickers.
3. Se escanea ese papel y se sube al sistema, que le estampa el QR.
4. El PDF en la nube ya tiene QR, pero el papel no. Entonces se vuelve a pasar el
   mismo papel por la impresora para estampar el QR encima.

Tres pasadas por impresora y escáner, y el papel es la única versión "real".

**Cómo queda con firma digital:**

1. Se sube el PDF con los datos del certificado.
2. El sistema le estampa el QR y lo firma digitalmente en un solo paso.
3. Si el cliente quiere papel, se imprime una vez, ya con todo.

La versión firmada es la original; el papel pasa a ser una copia. Se elimina el
escaneo, la firma a mano y la segunda impresión.

**Qué aporta la firma digital**, más allá de ahorrar pasos:

- Si alguien modifica una cifra del certificado, cualquier lector de PDF lo detecta
  y muestra que la firma está rota. Un sello escaneado se puede copiar; una firma
  digital, no.
- Queda constancia de quién lo emitió, con el respaldo de una entidad certificadora.
- Con sello de tiempo, además queda acreditada la fecha exacta de emisión.

**Qué hace falta para activarla:** un certificado digital de empresa (archivo `.p12`)
emitido por una entidad de certificación acreditada. En Perú las acredita INDECOPI.
Cuesta del orden de 100 a 300 soles al año, según el proveedor. El sistema funciona
igual sin firma; es una casilla que se activa cuando la empresa tenga su certificado.

**El puente con lo anterior:** el botón "PDF con QR para imprimir encima" sigue ahí.
Una empresa que todavía firme a mano puede seguir con su proceso de siempre y adoptar
la firma digital después, sin cambiar de sistema.

---

## 2. La página de verificación

Antes el QR llevaba directo al archivo en el bucket. Ahora lleva a una página del
sistema (`/v/<código>`), lo que cambia bastante las cosas:

- El enlace sigue funcionando aunque el archivo cambie de carpeta o de nombre.
- Un certificado se puede **anular**: el papel impreso sigue teniendo su QR, pero al
  escanearlo la página avisa que ya no es válido.
- La página muestra quién emitió el certificado, cuándo, si está firmado
  digitalmente y la huella SHA-256 del archivo.
- Le da cara de producto: el cliente final de tu cliente ve una página con la marca
  de la empresa, no un PDF suelto.

Cada certificado guarda su registro como un JSON dentro del mismo bucket, así que
**el sistema no necesita base de datos**. Eso mantiene el costo en casi cero y hace
que funcione igual en un servidor propio o en funciones serverless.

---

## 3. Por qué antes fallaba en Vercel

Dos límites, y ninguno se arreglaba con el bucket:

1. **El disco es de solo lectura.** La versión anterior guardaba cada PDF en la
   carpeta `uploads/` tres o cuatro veces por subida (el original, el combinado, el
   del QR, el PDF en blanco). En serverless eso falla siempre.
2. **El cuerpo de cada petición está limitado a unos 4.5 MB**, y los certificados
   escaneados pesan hasta 16 MB. Aunque se arregle lo primero, la subida falla igual.

**Cómo se resolvió:**

- Todo el procesamiento de PDFs ocurre **en memoria** (`geotop_saas/pdf_tools.py`).
  No se escribe un solo archivo en disco.
- El navegador sube el PDF **directo al bucket** con una URL firmada que genera el
  servidor. El archivo nunca pasa por la función, así que el límite de 4.5 MB deja
  de importar.
- Si el bucket todavía no tiene CORS habilitado, el sistema usa automáticamente un
  camino alternativo en el que el archivo sí pasa por el servidor. Funciona bien en
  la VM; en Vercel sirve solo para archivos de menos de 4.5 MB.

**Pendiente antes de subir a Vercel:** habilitar CORS en el bucket. Ya está el script:

```bash
python scripts/configurar_cors.py https://certificados.tuempresa.com
```

---

## 4. Multiempresa o un despliegue por empresa

El código soporta las dos formas, y se elige con variables de entorno.

**Un despliegue por empresa** (recomendado para empezar): cada cliente tiene su
proyecto en Vercel, su bucket y sus variables. Los datos de un cliente no se pueden
mezclar con los de otro ni por error, y si uno pide algo distinto se le cambia una
variable sin tocar a los demás. La contra es que cada alta es manual y actualizar a
diez clientes son diez despliegues, aunque con `git push` a varios proyectos
conectados al mismo repositorio es bastante llevadero. En Vercel, el plan Pro
(unos 20 dólares al mes) cubre varios proyectos en la misma cuenta, así que el costo
no crece por cliente.

**Un solo despliegue multiempresa**: se define `TENANTS_JSON` con la lista de
empresas y cada una entra por su subdominio (`geotop.tudominio.com`,
`otra.tudominio.com`). Una sola actualización sirve para todos y dar de alta a un
cliente es agregar una entrada. La contra es que un error de programación puede
cruzar datos entre empresas, y conviene mover la configuración a una base de datos
en lugar de una variable de entorno.

**Recomendación:** empieza con un despliegue por empresa. Con menos de cinco clientes
es más simple, más seguro y no te obliga a resolver la parte difícil desde el día
uno. El código ya está preparado para pasar a multiempresa cuando el volumen lo
justifique, sin reescribir nada.

---

## 5. Cómo está organizado el código

```
geotop_saas/
  config.py        Configuración por empresa: bucket, QR, firma, marca, plan.
                    Aplica los ajustes guardados desde el panel (overrides) y
                    cachea la lista de usuarios unos segundos (tenant_state).
  storage.py       Bucket S3 compatible: URLs firmadas, listados con caché
  pdf_tools.py     PDF en memoria: QR, combinar, PDF en blanco
  signing.py       Firma digital PAdES con pyHanko, con sello de tiempo (RFC 3161)
  certificates.py  El proceso completo y el registro de cada certificado
  users.py         Usuarios con nombre (por empresa, y también para el panel de plataforma)
  activity.py      Registro de actividad (quién subió, quién anuló y cuándo)
  billing.py       Planes, límites de uso y cobro por Stripe
  control.py       Registro de empresas dadas de alta desde el panel de plataforma
  auth.py          Login por usuario, con migración automática desde ADMIN_PASSWORD
  plataforma.py    Panel de plataforma: alta de empresas nuevas (/plataforma)
  webhooks.py      Webhook de Stripe
  api.py           API JSON del panel (certificados, usuarios, QR, facturación)
  web.py           Páginas (emitir, archivos, usuarios, actividad, ajustes)
  templates/       Interfaz, incluida templates/plataforma/ para el panel de plataforma

wsgi.py                    Arranque en la VM (systemd + nginx)
api/index.py                Arranque en Vercel
vercel.json                Configuración de Vercel
scripts/configurar_cors.py Habilita la subida directa desde el navegador
scripts/smoke_test.py      Prueba de humo de las rutas principales, sin bucket real
```

**Cómo se guardan los datos nuevos, sin base de datos:** cada empresa sigue
guardando todo en su propio bucket, como los certificados. `_usuarios/index.json`
(personas con acceso), `_actividad/AAAA-MM.json` (un archivo por mes) y
`_config/overrides.json` (ajustes guardados desde el panel: posición del QR,
marca, sello de tiempo) viven junto a `_registro/` en el mismo bucket. Lo único
que necesita un bucket aparte es el **registro de empresas** del panel de
plataforma (`CONTROL_BUCKET`), porque antes de dar de alta una empresa todavía
no existe su propio bucket.

La versión anterior (`app.py`) sigue intacta en la rama `main`, corriendo para
GEOTOP. Esta rama no la toca.

---

## 6. Qué se resolvió de la lista de venta

Por orden de importancia (ver commit `saas-multiempresa`):

1. **Usuarios con nombre.** Cada persona entra con su correo (`/usuarios`).
   Rol `admin` (gestiona usuarios, ajustes y facturación) u `operador` (sube y
   consulta certificados). Las empresas que ya tenían `ADMIN_PASSWORD` ven, la
   primera vez, una pantalla para crear su cuenta de administrador usando esa
   contraseña como llave de una sola vez; desde ahí en adelante se entra con
   nombre y correo.
2. **Registro de actividad** (`/actividad`). Queda quién emitió, quién anuló
   y quién eliminó cada certificado, y quién entró y salió.
3. **Panel de alta de clientes** (`/plataforma`). Da de alta una empresa nueva
   desde un formulario (datos, bucket, plan, administrador inicial) sin crear
   un despliegue a mano. Requiere configurar `CONTROL_BUCKET` y
   `PLATFORM_ADMIN_PASSWORD` (ver `.env.example`); si no están definidas, el
   sistema sigue funcionando exactamente igual que antes.
4. **Ajuste visual del QR** (`/ajustes/qr`, enlazado desde Ajustes). Arrastra
   el QR sobre una vista previa real del PDF (con pdf.js) y guarda la posición
   sin tocar variables de entorno ni redeployar.
5. **Cobro** (`billing.py`). Catálogo de planes con límites de certificados/mes
   y usuarios, checkout y portal de cliente de Stripe, webhook que actualiza el
   estado de la suscripción. El plan "manual" (una empresa por variables de
   entorno) nunca tiene límites; los planes con límite solo aplican a empresas
   dadas de alta desde el panel de plataforma. Necesita `STRIPE_SECRET_KEY` y
   los `STRIPE_PRICE_*` de cada plan para activarse; sin eso, el checkout
   avisa con un error claro en vez de fallar.
6. **Sello de tiempo.** Ya estaba soportado en `signing.py`; ahora se ve
   claramente en Ajustes y se puede activar desde el panel de plataforma o con
   `SIGNING_TIMESTAMP_URL` (por ejemplo, la TSA gratuita de FreeTSA).

Pendiente real antes de vender con cobro activado: dar de alta el producto y
los precios en el dashboard de Stripe y copiar sus IDs a `STRIPE_PRICE_*`, y
decidir si el checkout se ofrece en USD o en soles.

---

## 7. La interfaz y las dos marcas

El sistema tiene dos marcas conviviendo, y la distinción importa para vender:

- **La de la empresa que emite** manda en el panel, en la pantalla de acceso y
  arriba de la página de verificación. Cada empresa carga su logo y elige sus
  colores desde `/ajustes/identidad`, sin tocar variables de entorno ni pedirte
  nada. Si todavía no cargó ninguno, se dibuja un monograma con sus iniciales:
  antes el valor por defecto era el logo de GEOTOP, así que toda empresa nueva
  arrancaba con la marca de otra.
- **La del producto** (`PLATFORM_BRAND_NAME`, por defecto *Certinube*) firma
  discretamente el panel y respalda la página de verificación. Para el cliente
  final que escanea el QR es la señal de que detrás hay un sistema, no un PDF
  suelto.

El logo que sube cada empresa se guarda en su propio bucket y se sirve desde
`/marca/logo` con `Content-Security-Policy: default-src 'none'` y `nosniff`;
los SVG con código dentro se rechazan, porque se sirven desde nuestro dominio.

**El sistema visual** está definido una sola vez, en `templates/base.html`:

- Paleta grafito y papel, con el color de cada empresa como único acento. El
  mismo producto se lee como de cada cliente.
- IBM Plex Sans para la interfaz e IBM Plex Mono para códigos de verificación,
  series y huellas SHA-256, con cifras tabulares.
- Marcas de graduación (la escala de un instrumento de medición) como recurso
  estructural, en vez de tarjetas todas iguales.
- Estructura de aplicación: rail de navegación fijo y contenido a todo el ancho,
  que en pantallas chicas se convierte en un menú lateral.

Está revisada contra las
[Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines):
foco visible, `prefers-reduced-motion`, etiquetas en todos los campos, textos
alternativos, enlace para saltar al contenido y áreas seguras en móviles.

---

## 8. Probarlo en local

```bash
pip install -r requirements.txt
cp .env.example .env    # completa las claves del bucket
python wsgi.py
```

Queda en http://localhost:8081. Con `ADMIN_PASSWORD` definido, pide iniciar sesión
al entrar (la primera vez, para crear el usuario administrador). La página de
verificación (`/v/<código>`) es pública a propósito: cualquiera debe poder
comprobar un certificado sin tener cuenta.

Para revisar rápidamente que las rutas principales no se rompieron, sin
necesitar un bucket real:

```bash
python scripts/smoke_test.py
```

Para ver la interfaz con datos de ejemplo (usuarios, certificados) sin bucket real:

```bash
python scripts/run_dev_preview.py
# http://127.0.0.1:5055 — demo@empresa.com / demodemo123
```
