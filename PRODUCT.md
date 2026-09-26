# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Empresa emisora (cliente que paga):** laboratorios de calibración y ensayo, empresas de topografía y geodesia, extintoras, fumigadoras, inspectoras y certificadoras, empezando por Arequipa (Perú) y luego a nivel nacional. Quien opera el panel es un administrador u operador de oficina que emite decenas o cientos de certificados al mes desde una computadora de escritorio, casi siempre con el PDF ya generado por otro sistema o por Word.
- **Quien verifica (cliente final de la empresa):** un ingeniero, supervisor, comprador o fiscalizador que recibe un certificado impreso o en PDF, escanea el QR con el celular (a veces en campo, junto al equipo) y necesita saber en segundos si el documento es auténtico. No tiene cuenta ni instala nada.
- **Prospecto:** dueño o gerente de una de esas empresas que llega por WhatsApp, correo o un video de 20 segundos y decide si pide una demostración.
- **Operador de la plataforma:** Sebastián Chirinos Negrón (desarrollador y dueño de Certinube) da de alta empresas y activa o suspende cuentas desde el panel de plataforma.

## Product Purpose

Certinube es un sistema de administración de certificados en la nube con firma digital y código QR de verificación. Reemplaza el ciclo de "tres pasadas" (imprimir, firmar y sellar a mano, escanear, volver a imprimir el QR) por una sola: la empresa sube su PDF y el sistema le estampa el QR, sus sellos y firmas escaneadas en capas, lo firma digitalmente con sello de tiempo y lo guarda organizado. Quien lo recibe escanea el QR y ve una página pública que confirma que es válido y que no fue alterado. Éxito: menos falsificaciones y reclamos para la empresa, y verificación inmediata sin llamadas para sus clientes.

## Positioning

La verificación no es "un QR que abre un PDF": la página pública muestra si el documento está firmado, con sello de tiempo, y su huella SHA-256, y detecta cualquier edición posterior. Cada empresa conserva su propia marca (logo y colores) en el panel y en la verificación; Certinube solo respalda discretamente.

## Operating Context

- Oficina: el administrador emite certificados en lote desde el navegador, ordena en carpetas, busca, descarga, anula, gestiona usuarios y revisa la actividad.
- Campo: el verificador escanea el QR desde un celular, a veces con mala señal y al sol.
- Venta: WhatsApp es el canal principal en Perú; se envía un video corto y, si hay interés, una demostración en vivo y una cotización.
- Multiempresa: cada empresa tiene su propio bucket (Backblaze B2 compatible S3), sin base de datos; la persistencia es JSON en el bucket.

## Capabilities and Constraints

- Stack existente: Flask + plantillas Jinja + JavaScript sin framework; pdf.js para el editor; PyPDF2/reportlab/pyHanko para PDF y firma PAdES; RFC 3161 para sello de tiempo.
- Rutas: acceso (`/entrar`), emitir (`/`), certificados y carpetas (`/archivos`), usuarios, actividad, ajustes, posición del QR con plantilla propia y estampas en capas (`/ajustes/qr`), identidad (`/ajustes/identidad`), verificación pública (`/v/<código>`), panel de plataforma (`/plataforma`).
- Roles: administrador y operador.
- Planes: Básico S/ 99 (sin firma digital, 150 documentos/mes, 3 usuarios), Integridad S/ 199 (sello propio no acreditado, 400/mes, 6 usuarios), Profesional S/ 349 (firma acreditada INDECOPI que la empresa compra aparte, ~S/ 708/año; 1 500/mes, 15 usuarios). Los precios no se muestran a prospectos en el primer contacto; se envían cuando piden la demo.
- El sello del plan Integridad no tiene validez legal plena; nunca debe presentarse como firma acreditada.
- No hay aún una landing pública; se está creando en este rediseño.

## Brand Commitments

- Nombre del producto: **Certinube** (decidido). Logo, colores y tipografía pueden evolucionar.
- Dos marcas: la de la empresa emisora manda en su panel, en su acceso y arriba de su página de verificación; Certinube firma discretamente y respalda la verificación.
- Voz: español de Perú, directa, técnica sin jerga, sin exageraciones. Trato de "usted" en todo lo que ven prospectos y clientes finales (landing, verificación pública, mensajes de venta, cotizaciones). El panel interno de cada empresa conserva el "tú" con el que fue escrito, porque lo usa su propio personal a diario; cambiarlo es decisión del dueño, no del rediseño.

## Evidence on Hand

- Un cliente real del rubro (topografía) con más de 900 certificados en la nube; hoy usa la versión con QR que abre el PDF, sin firma digital. No se nombra en materiales públicos sin su permiso.
- Video de demostración de 20 s con empresa ficticia "Laboratorio Demo" (`brag-output-v2/brag.mp4`) y certificado de ejemplo firmado (`demo-output/`).
- No existen testimonios, logos de clientes, cifras de ahorro ni certificaciones propias: no inventarlos.

## Product Principles

1. La verificación tiene que convencer en tres segundos a alguien que no conoce a la empresa.
2. La marca de la empresa cliente va primero; Certinube es el respaldo, no el protagonista, dentro del producto.
3. Honestidad sobre la firma: cada plan dice exactamente qué firma incluye.
4. El panel es herramienta de trabajo diario: rapidez, claridad y cero sorpresas antes que decoración.
5. Todo debe funcionar sin instalar nada, desde el navegador y el celular.

## Accessibility & Inclusion

Cumplir WCAG 2.2 AA: foco visible, contraste, etiquetas en todos los campos, `prefers-reduced-motion`, uso con teclado. La página de verificación debe funcionar bien en celulares de gama baja y con conexión lenta.
