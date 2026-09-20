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

---

## 9. Firma digital en Perú: costo, requisitos y alternativas

Esto responde a la pregunta de fondo antes de fijar precios: ¿cuánto cuesta
de verdad que un certificado quede firmado con validez legal, y hay alguna
forma más barata de dar un resultado parecido?

### El certificado que corresponde no es el más barato

En Perú, la entidad competente en firmas digitales es
[INDECOPI](https://www.gob.pe/institucion/indecopi/tema/firma-digital), que
acredita a los Prestadores de Servicios de Certificación (PSC) autorizados
para emitir certificados con validez legal. La lista oficial es el
[ROPS](https://www.indecopi.gob.pe/web/firmas-digitales/lista-de-Servicios-de-confianza-trusted-services-list-tsl-)
(Registro Oficial de Prestadores de Servicios de Certificación).

Estos PSC venden varios tipos de certificado, y no todos sirven igual para
este sistema, porque el sistema firma **sin que nadie esté presente en el
momento** (el operador sube el PDF y se va; la firma ocurre sola en el
servidor). Comparando precios de [Llama.pe](https://llama.pe/precios) (dos
fuentes independientes, Llama.pe y [ABCiD](https://abcid.pe/), coinciden en
el mismo precio para el mismo producto):

| Tipo de certificado | Para quién es | 1 año | ¿Sirve para firmar sin nadie presente? |
|---|---|---|---|
| Persona natural (DNI/CE) | Una persona firmando a título propio | S/ 79 | No de forma limpia: identifica a una persona, no a la empresa |
| Profesional | Un profesional colegiado | S/ 109 | Igual que el anterior |
| Documentos electrónicos PDF | Una empresa, para firmar PDFs | S/ 177 | Zona gris: pensado para que alguien firme, no necesariamente para un servidor desatendido |
| **Agente Automatizado / Sello Electrónico** | Una empresa, firma desatendida | **S/ 708** | **Sí — es exactamente para esto** |
| Operador de Servicios Electrónicos (OSE) | Trámites ante SUNAT | S/ 944 | No aplica (es para facturación electrónica) |

El de **Agente Automatizado** (también llamado "sello electrónico") es el
que corresponde: la ley peruana (Decreto Legislativo 1310) lo define
específicamente para que una persona jurídica firme electrónicamente **sin
incorporar los datos de un representante legal**, pensado para sistemas
automáticos como este. Con 2 o 3 años de vigencia sale más barato por año
(Llama.pe: S/ 1180 por 2 años, S/ 1652 por 3 años → unos S/ 550-590 al año).
Se entrega en formato **.p12**, que es exactamente lo que `signing.py` ya
sabe cargar.

**Requisitos para tramitarlo** (repetidos en Llama.pe y ABCiD):
- DNI vigente del representante legal (el último emitido por RENIEC).
- RUC de la empresa con código QR, con no más de 7 días de antigüedad.
- Poder del representante legal vigente, con código QR, con no más de 3
  meses de antigüedad.
- Validación de identidad (puede tardar minutos o 1-2 días hábiles).

**Tiempo de emisión:** entre 1 y 2 días hábiles después de pagar y validar
la identidad.

**Quién lo compra:** la empresa cliente, no nosotros. El certificado
identifica a *su* razón social ante notario/RENIEC, así que el trámite
(DNI, RUC, poder) lo tiene que hacer su representante legal. Nosotros
recibimos el archivo `.p12` y la contraseña, los cargamos en
`SIGNING_P12_BASE64` / `SIGNING_P12_PASSWORD`, y desde ahí el sistema firma
solo. No revendemos certificados: sería asumir una responsabilidad legal
que le corresponde a la empresa dueña del certificado.

**Sello de tiempo (RFC 3161):** no encontramos un proveedor peruano con
precio publicado para esto en particular. No hace falta que sea peruano —
el protocolo es un estándar internacional (RFC 3161) y `signing.py` ya lo
soporta vía `SIGNING_TIMESTAMP_URL`. Para empezar sin costo existen
autoridades públicas como [FreeTSA](https://freetsa.org/) (gratis, sin
garantía de disponibilidad); si el volumen lo justifica más adelante,
proveedores internacionales como Sectigo o GlobalSign cobran del orden de
$0.02-0.10 por sello o una suscripción anual, sin relación con el país de
la empresa firmante.

### La alternativa: emitir el certificado nosotros mismos

Es técnicamente posible generar una autoridad certificadora propia y, con
ella, un certificado de firma por cada empresa cliente, sin pasar por
INDECOPI. Ya está implementado y probado (`scripts/emitir_certificado_propio.py`):
genera una raíz una sola vez para toda la plataforma, y con ella emite un
`.p12` por empresa, listo para pegar en `SIGNING_P12_BASE64`.

**Lo que esto da de verdad:** el PDF queda firmado con una firma
criptográfica real. Si alguien lo altera después de firmado -cambia una
cifra, reemplaza una página-, cualquier lector de PDF (Adobe Reader
incluido) lo detecta y lo marca como alterado. Eso es una integridad
genuina, no cosmética. Lo probamos de punta a punta: se firma, se valida
como intacta, y al alterar un carácter del PDF la validación lo marca roto
-igual que con un certificado acreditado-.

**Lo que NO da:** validez legal automática. Un certificado de una autoridad
que no está en el ROPS de INDECOPI no lo reconoce ningún lector de PDF por
defecto. En la prueba, el mismo PDF firmado se valida como `confiable: True`
si se instala nuestra raíz como certificado de confianza, pero
`confiable: False` -aunque `intacta: True`- si no se instala. Es decir: para
un tercero que no instaló nuestra raíz, la firma se ve como "de un firmante
desconocido", no como inválida, pero tampoco como reconocida. Sirve como
control interno de integridad (auditoría, control de calidad, o para un
cliente que confía en nosotros y no necesita más), pero no reemplaza una
firma acreditada si hace falta que la reconozca automáticamente cualquier
tercero, o si hay una obligación legal de usar una firma con ese respaldo.

Por eso el catálogo de planes (sección 10) separa esto en dos niveles
("Integridad" con sello propio, "Profesional" con firma acreditada), en vez
de presentarlos como si dieran lo mismo.

### Tipo de cambio de referencia

Los precios de la sección siguiente se dan en soles y en dólares. El tipo
de cambio usado como referencia es **S/ 3.36 por dólar** (BCRP, setiembre de
2026). No se actualiza solo: si pasa mucho tiempo sin revisar esto, conviene
chequear el tipo de cambio actual antes de anunciar precios nuevos.

---

## 10. Planes y precios (soles y dólares)

La diferencia real entre planes no es cuántos certificados emite la
empresa -eso es un límite razonable, pero secundario-. La diferencia real
es **qué tan lejos llega el proceso de tres pasadas** descrito en la
sección 1. Por eso cada plan dice explícitamente qué firma incluye.

| | **Básico** | **Integridad** | **Profesional** |
|---|---|---|---|
| Precio | S/ 99 · US$ 29 /mes | S/ 199 · US$ 59 /mes | S/ 349 · US$ 99 /mes |
| Firma digital | No | Sello propio (no acreditado) | Firma acreditada (INDECOPI) |
| ¿Agiliza el proceso físico? | **No** — siguen las tres pasadas (imprimir, firmar y sellar a mano, escanear, subir, reimprimir el QR) | Sí — una sola pasada | Sí — una sola pasada, con validez legal plena |
| Certificados/mes | 150 | 400 | 1500 |
| Usuarios | 3 | 6 | 15 |
| Costo aparte que paga la empresa | Ninguno | Ninguno (la raíz y el certificado los emitimos nosotros) | El certificado acreditado (~S/ 708/año ≈ S/ 59/mes), que la empresa compra y renueva directamente a un PSC |

**Por qué el plan Básico existe y por qué no hay que disculparse por él:**
es exactamente lo que GEOTOP usa hoy (con su tarifa particular de $15/mes,
que es un precio ya negociado, no la referencia para un cliente nuevo). Sirve
a una empresa que solo quiere dejar de tener los certificados sueltos en una
carpeta y ganar una página de verificación pública por QR. No promete
ahorrar tiempo porque no lo hace: el papel se sigue firmando y sellando a
mano igual que siempre. Decirlo así en la venta, en vez de dejar que el
cliente lo descubra solo, evita una mala sorpresa.

**Por qué el plan Integridad es el punto medio real:** convierte el proceso
en una sola pasada -la ganancia de tiempo más grande- sin que la empresa
tenga que hacer ningún trámite ante un PSC. Es la opción correcta para
quien quiere agilizar ya, y evaluar después si necesita el respaldo legal
completo.

**Por qué el plan Profesional no incluye el certificado en el precio:** el
certificado identifica a la empresa cliente, no a nosotros, así que tiene
que salir a su nombre. Cobrarlo como si fuera nuestro sería, además de
técnicamente raro, asumir una responsabilidad legal ajena. Lo que sí
cobramos es el software, el soporte, y la integración -que es lo que de
verdad hacemos-.

**Sobre el cobro en la plataforma (`billing.py`):** `BILLING_CURRENCY` fija
en qué moneda se cobra de verdad en cada despliegue (Stripe cobra en una
sola moneda por precio configurado); los dos números en pantalla son
siempre informativos para que la empresa compare. Los tres niveles de firma
(`"no"`, `"propia"`, `"acreditada"`) están en `billing.PLANS` como el campo
`firma`, y son la base para más adelante bloquear en el código que una
empresa del plan Básico no pueda simplemente activar `SIGNING_ENABLED` sin
pasar por soporte -hoy es una distinción de venta, todavía no una
restricción forzada en el código-.
