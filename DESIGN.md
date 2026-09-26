---
name: Certinube
description: Certificados con firma digital y QR de verificación; la interfaz se compone con la gramática del informe de calibración.
colors:
  firma: "#1F4E8C"
  firma-hover: "#183F73"
  tinta: "#141B24"
  acero: "#4A5561"
  acero-claro: "#5C6670"
  linea: "#CDD3D8"
  linea-suave: "#E3E6E8"
  papel: "#F2F2EF"
  superficie: "#FFFFFF"
  superficie-2: "#F7F7F5"
  valido: "#17704A"
  valido-fondo: "#EAF4EE"
  valido-filete: "#B7D8C4"
  anulado: "#B3261E"
  anulado-fondo: "#FBEDEC"
  anulado-filete: "#EDC2BE"
  atencion: "#8F5200"
  atencion-fondo: "#FBF3E6"
  info-fondo: "#EDF2F8"
typography:
  display:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(2.2rem, 3.6vw, 3.25rem)"
    fontWeight: 800
    lineHeight: 1.02
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(1.9rem, 3.2vw, 2.85rem)"
    fontWeight: 800
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  veredicto:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 800
    lineHeight: 1.1
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "1.625rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "\"tnum\""
  body-sitio:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "\"tnum\""
  boton:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.2
  boton-sitio:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "1rem"
    fontWeight: 700
    lineHeight: 1.2
  label:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0.08em"
  etiqueta:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 700
    letterSpacing: "0.06em"
  codigo:
    fontFamily: "Source Code Pro, ui-monospace, Menlo, Consolas, monospace"
    fontSize: "1rem"
    fontWeight: 600
    letterSpacing: "0.08em"
  huella:
    fontFamily: "Source Code Pro, ui-monospace, Menlo, Consolas, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.55
rounded:
  chico: "3px"
  base: "4px"
  grande: "6px"
spacing:
  xs: "0.35rem"
  sm: "0.6rem"
  md: "1rem"
  lg: "1.25rem"
  xl: "1.6rem"
  pagina-x: "2.25rem"
  margen-sitio: "clamp(16px, 4vw, 40px)"
  seccion: "clamp(3.5rem, 8vw, 6.5rem)"
components:
  button-accion:
    backgroundColor: "{colors.firma}"
    textColor: "{colors.superficie}"
    typography: "{typography.boton}"
    rounded: "{rounded.base}"
    padding: "0.55rem 1rem"
    height: "38px"
  button-accion-hover:
    backgroundColor: "{colors.firma-hover}"
  button-accion-sitio:
    backgroundColor: "{colors.firma}"
    textColor: "{colors.superficie}"
    typography: "{typography.boton-sitio}"
    rounded: "{rounded.base}"
    padding: "0.75rem 1.35rem"
    height: "48px"
  button-suave:
    backgroundColor: "{colors.superficie}"
    textColor: "{colors.tinta}"
    typography: "{typography.boton}"
    rounded: "{rounded.base}"
    padding: "0.55rem 1rem"
    height: "38px"
  button-suave-hover:
    backgroundColor: "{colors.superficie-2}"
  button-peligro:
    backgroundColor: "{colors.superficie}"
    textColor: "{colors.anulado}"
    typography: "{typography.boton}"
    rounded: "{rounded.base}"
    padding: "0.55rem 1rem"
    height: "38px"
  button-peligro-hover:
    backgroundColor: "{colors.anulado-fondo}"
  button-chico:
    padding: "0.35rem 0.7rem"
    height: "30px"
  campo:
    backgroundColor: "{colors.superficie}"
    textColor: "{colors.tinta}"
    rounded: "{rounded.base}"
    padding: "0.55rem 0.75rem"
    height: "40px"
  etiqueta-valido:
    backgroundColor: "{colors.valido-fondo}"
    textColor: "{colors.valido}"
    typography: "{typography.etiqueta}"
    rounded: "{rounded.chico}"
    padding: "0.16rem 0.5rem"
  etiqueta-anulado:
    backgroundColor: "{colors.anulado-fondo}"
    textColor: "{colors.anulado}"
    typography: "{typography.etiqueta}"
    rounded: "{rounded.chico}"
    padding: "0.16rem 0.5rem"
  etiqueta-atencion:
    backgroundColor: "{colors.atencion-fondo}"
    textColor: "{colors.atencion}"
    typography: "{typography.etiqueta}"
    rounded: "{rounded.chico}"
    padding: "0.16rem 0.5rem"
  etiqueta-neutra:
    backgroundColor: "{colors.superficie-2}"
    textColor: "{colors.acero}"
    typography: "{typography.etiqueta}"
    rounded: "{rounded.chico}"
    padding: "0.16rem 0.5rem"
  tarjeta:
    backgroundColor: "{colors.superficie}"
    rounded: "{rounded.grande}"
  tarjeta-cabecera:
    backgroundColor: "{colors.superficie-2}"
    textColor: "{colors.tinta}"
    padding: "0.8rem 1.25rem"
  tarjeta-cuerpo:
    padding: "1.25rem"
  hoja:
    backgroundColor: "{colors.superficie}"
    rounded: "{rounded.grande}"
  veredicto-valido:
    backgroundColor: "{colors.valido-fondo}"
    textColor: "{colors.valido}"
    typography: "{typography.veredicto}"
    padding: "1.35rem 1.35rem 1.25rem"
  veredicto-anulado:
    backgroundColor: "{colors.anulado-fondo}"
    textColor: "{colors.anulado}"
    typography: "{typography.veredicto}"
    padding: "1.35rem 1.35rem 1.25rem"
  veredicto-desconocido:
    backgroundColor: "{colors.atencion-fondo}"
    textColor: "{colors.atencion}"
    typography: "{typography.veredicto}"
    padding: "1.35rem 1.35rem 1.25rem"
  tabla-cabecera:
    backgroundColor: "{colors.superficie-2}"
    textColor: "{colors.acero}"
    typography: "{typography.label}"
    padding: "0.72rem 1.25rem"
  rail:
    backgroundColor: "{colors.superficie-2}"
    textColor: "{colors.acero}"
    width: "248px"
  rail-item:
    textColor: "{colors.acero}"
    rounded: "{rounded.base}"
    padding: "0.52rem 0.8rem"
  rail-item-activo:
    backgroundColor: "{colors.superficie}"
    textColor: "{colors.tinta}"
    rounded: "{rounded.base}"
    padding: "0.52rem 0.8rem"
---

# Design System: Certinube

## Overview

**Creative North Star: "El Informe de Calibración"**

La interfaz de Certinube se compone con la gramática del mismo documento que emiten sus clientes: un certificado ISO/IEC 17025. Cada pantalla es una hoja blanca apoyada sobre una mesa gris cálido. Arriba lleva una cabecera con referencia y filete doble; el contenido va en fichas de etiqueta y valor dentro de celdas con filete, los listados son tablas de resultados y el estado se estampa con un sello circular. Quien usa el panel, quien lo verifica en campo y quien lo evalúa desde la landing leen el mismo idioma visual que ya conocen del papel.

El sistema es denso, sobrio y de oficina técnica. La jerarquía la marcan los filetes, las versalitas pequeñas y el peso tipográfico, no el color. El color casi no aparece: la acción la pone la marca de la empresa (en el panel) o el azul tinta de firma (en las superficies de Certinube), y el verde y el rojo quedan reservados al veredicto del certificado. Se rechaza el SaaS genérico: nada de tarjetas con icono en rejilla, degradados ni capturas dentro de una laptop.

Conviven dos marcas. La empresa emisora manda en su panel, su acceso y la cabecera de su página de verificación; Certinube respalda discretamente con su símbolo (el patrón de posición de un QR) al pie. En la landing, el panel de plataforma y la página de empresa inexistente, Certinube es la única identidad.

**Key Characteristics:**
- Hoja blanca (`superficie`) sobre mesa gris cálido (`papel`); tinta azul-negra para el texto.
- Cabecera de página con filete doble de 3 px en tinta.
- Rótulos en versalitas pequeñas con tracking (mayúsculas de 0.6875rem a 0.08em).
- Cifras tabulares en todo el sistema; monoespaciada solo para códigos, series y huellas.
- Esquinas de documento: 3, 4 y 6 px.
- Sello circular vectorial como único portador visual del estado.
- Elevación declarada una sola vez por superficie.

## Colors

Una paleta de papel y tinta casi acromática, con un solo azul de acción y dos colores de estado que no se usan para nada más.

### Primary
- **Azul tinta de firma** (`firma`): el color de acción de Certinube en sus superficies propias: botones principales, enlaces, foco y cursor de la landing; acento del panel de plataforma; relleno del cuadro central del símbolo cuando no hay marca de empresa; sello del certificado dibujado. Al pasar el cursor baja a **Azul tinta profundo** (`firma-hover`).
- **Color de la empresa** (variables `--primario` y `--acento`, sin valor fijo): en el panel de cada empresa, la acción la define la propia empresa desde Identidad. `--primario` rellena el botón "Emitir certificado" del índice lateral, el monograma y el cuadro central del símbolo de Certinube que firma al pie; `--acento` colorea los botones primarios, los enlaces, el foco, el ítem activo del índice y el botón "Ver el certificado original" de la verificación. Certinube nunca impone su azul dentro del panel de una empresa.

### Secondary
- **Verde válido** (`valido`, con `valido-fondo` y `valido-filete`): exclusivamente para "certificado válido", "firmado" y confirmaciones de éxito. Texto de aviso de éxito en #0F5234.
- **Rojo anulado** (`anulado`, con `anulado-fondo` y `anulado-filete`): exclusivamente para "anulado", "alterado", errores y acciones destructivas. Texto de aviso de error en #8A1C16.

### Tertiary
- **Ámbar de atención** (`atencion`, con `atencion-fondo`): certificado no registrado, advertencias y eventos de usuarios en la actividad.
- **Fondo informativo** (`info-fondo`): zonas de arrastre en espera, plan actual y avisos informativos (texto #1B3F6B, filete #C8D6E8).

### Neutral
- **Mesa gris cálido** (`papel`): fondo de toda página y `theme-color` del navegador.
- **Hoja** (`superficie`): tarjetas, tablas, hojas de verificación, campos.
- **Banda de cabecera** (`superficie-2`): cabeceras de tabla y de tarjeta, índice lateral, franjas de acción al pie de una hoja.
- **Tinta azul-negra** (`tinta`): texto principal, filete doble, línea de firma, cierre oscuro de la landing.
- **Acero** (`acero`): texto secundario y bajadas (7.6:1 sobre blanco).
- **Acero claro** (`acero-claro`): rótulos y metadatos (4.7:1 sobre blanco; el mínimo para texto pequeño).
- **Filete** (`linea`): bordes de tarjeta, campos y divisiones mayores.
- **Filete interior** (`linea-suave`): divisiones entre filas de fichas y tablas.

### Named Rules
**La Regla del Veredicto.** El verde solo dice "válido" y el rojo solo dice "anulado" o "alterado". Nunca decoran, nunca marcan una marca, nunca ilustran. Si un elemento verde o rojo no habla del estado de un certificado o del resultado de una acción, está mal.

**La Regla de las Dos Marcas.** Dentro del panel de una empresa, la acción es el color de esa empresa. El azul tinta de firma vive solo donde Certinube es la identidad: landing, panel de plataforma y página de empresa inexistente.

**La Regla de la Mesa y la Hoja.** El fondo es siempre la mesa gris cálido y el contenido va sobre hojas blancas. No se pinta una sección entera de color, salvo el cierre en tinta de la landing.

## Typography

**Display Font:** Libre Franklin (con system-ui, -apple-system, Segoe UI, sans-serif)
**Body Font:** Libre Franklin
**Label/Mono Font:** Source Code Pro (con ui-monospace, Menlo, Consolas, monospace), solo para códigos, series y huellas

**Character:** Una grotesca americana de oficina, sólida en los pesos altos y neutra en el texto corrido, como la tipografía de un informe técnico bien compuesto. La monoespaciada funciona como la máquina de escribir del laboratorio: aparece solo donde un dato se transcribe carácter por carácter.

### Hierarchy
- **Display** (800, clamp(2.2rem, 3.6vw, 3.25rem), 1.02): solo la pregunta de portada de la landing. Tracking −0.035em.
- **Headline** (800, clamp(1.9rem, 3.2vw, 2.85rem), 1.08): títulos de sección de la landing, con ancho máximo de 26ch.
- **Veredicto** (800, 1.75rem, 1.1): "Certificado válido / anulado / no encontrado" en la página de verificación; 1.5rem por debajo de 420 px.
- **Title** (700, 1.625rem, 1.2): título de página en el panel y en la plataforma; 1.375rem en móvil.
- **Body** (400, 15px, 1.5): panel y plataforma. Bajadas con un máximo de 70ch.
- **Body sitio** (400, 17px, 1.55): landing; baja a 16px por debajo de 620 px. Bajadas de 40 a 60ch.
- **Label** (600, 0.6875rem, 0.08em, mayúsculas): rótulos de campo, cabeceras de tabla y de ficha, grupos del índice. En la landing se usa una variante más marcada (700, 0.72–0.75rem, 0.09–0.1em).
- **Código** (Source Code Pro 600, 1rem, 0.08em): código de verificación. **Huella** (Source Code Pro 400, 0.75rem, 1.55): SHA-256, con corte en cualquier carácter.

### Named Rules
**La Regla de la Máquina de Escribir.** Source Code Pro solo para códigos de verificación, números de serie, números de certificado y huellas. Nunca para títulos, rótulos, botones ni cifras comunes; las cifras comunes usan Libre Franklin con `tabular-nums`, que está activado en todo el `body`.

**La Regla del Rótulo.** Toda etiqueta de un par etiqueta/valor, toda cabecera de tabla y todo grupo de navegación se escribe en versalitas pequeñas: mayúsculas de 0.6875rem, peso 600–700, tracking de 0.06–0.1em, en acero o acero claro. El valor va en caja normal y en tinta.

## Layout

**Panel de empresa:** índice lateral fijo de 248 px (`superficie-2`, filete a la derecha) más una hoja de trabajo fluida. El `main` lleva 1.9rem × 2.25rem de padding en escritorio, 1.35rem × 1.15rem por debajo de 1000 px y 1.1rem × 1rem por debajo de 620 px. Por debajo de 1000 px el índice se vuelve un cajón que se desliza desde la izquierda sobre un velo en tinta al 42 %, con una barra superior blanca que lleva el logo de la empresa.

**Panel de plataforma:** sin índice. Cabecera blanca con el símbolo de Certinube y un menú con subrayado de 2 px en el ítem activo; contenido centrado a 1120 px.

**Verificación:** una sola columna de 560 px como máximo, centrada, con padding superior `max(1.25rem, 4vh)`. Está pensada primero para el celular.

**Landing:** contenedor de 1240 px con margen lateral `clamp(16px, 4vw, 40px)` y cabecera fija de 68 px (60 px en móvil) con fondo de papel translúcido. La portada reparte 5/12 para el texto y 7/12 para la mesa. En la mesa, el certificado dibujado y la lectura de verificación se superponen solo sobre el margen exterior de la hoja; debajo de 1200 px se apilan. Las secciones llevan `clamp(3.5rem, 8vw, 6.5rem)` de padding vertical y se separan con un filete. Los pasos alternan texto (4/12) y captura (8/12); los planes van en tres columnas unidas por filetes.

**Ritmo:** fichas y tablas con 0.7rem de padding vertical por fila; tarjetas con 1.25rem de padding; 1.6rem bajo la cabecera de página; 0.6rem entre acciones. En la landing los espaciados son fluidos con `clamp()`.

**Puntos de corte observados:** 1200 (la mesa se apila), 1020 (landing a una columna, sin navegación), 1000 (el índice pasa a cajón), 760 (los planes y la comparación se apilan), 620 (móvil), 420 (ajustes de la verificación).

## Elevation & Depth

El sistema es plano, con una sola metáfora de profundidad: la hoja apoyada en la mesa. La mayoría de las superficies se separan por filete (borde de 1 px en `linea`) y cambio tonal (`superficie` sobre `papel`, `superficie-2` para bandas). Solo la hoja de verificación, las capturas y el certificado dibujado se elevan, y lo hacen con una sombra que ya incluye su propio filete de 1 px, así que no llevan borde. Las capas flotantes (modal, notificaciones, cajón del índice) usan una sombra ancha y difusa.

### Shadow Vocabulary
- **Hoja** (`box-shadow: 0 0 0 1px rgba(20,27,36,.12), 0 1px 2px rgba(20,27,36,.06), 0 8px 22px -12px rgba(20,27,36,.2)`): hoja de verificación. En la landing la cola es más larga (`0 24px 48px -24px rgba(20,27,36,.35)`, filete a .1) para el certificado dibujado y las capturas.
- **Lectura** (`box-shadow: 0 0 0 1px rgba(20,27,36,.14), 0 2px 6px rgba(20,27,36,.08), 0 30px 60px -24px rgba(20,27,36,.45)`): la lectura de verificación que flota sobre el certificado de la landing.
- **Elevada** (`box-shadow: 0 18px 44px -14px rgba(20,27,36,.32)`): modal de confirmación, notificaciones y cajón del índice en móvil.
- **Ítem activo** (`box-shadow: 0 0 0 1px var(--linea), 0 1px 2px rgba(20,27,36,.06)`): ítem activo del índice lateral, una hoja pequeña sobre la banda.
- **Canto de botón** (`box-shadow: inset 0 -1px 0 rgba(20,27,36,.18)`, 2px en la landing): da grosor al botón de acción principal.

### Named Rules
**La Regla de la Elevación Única.** Cada superficie declara su profundidad una sola vez: un filete de 1 px **o** una sombra que incluye su propio filete. Nunca un borde más una sombra ancha.

## Shapes

Esquinas de documento, apenas suavizadas: 3 px (`chico`) para etiquetas de estado, el anillo de foco y los botones pequeños internos; 4 px (`base`) para botones, campos, avisos e ítems del índice; 6 px (`grande`) para tarjetas, la hoja de verificación, el modal, la lectura y las capturas. El certificado dibujado de la landing y su rótulo "Documento de ejemplo" usan 2 px porque imitan papel.

El filete es la forma dominante. **Filete doble** de 3 px (`3px double`) en tinta bajo la cabecera de página y en `currentColor` bajo el veredicto; **filete superior** de 3 px en tinta para el modal y en el color del estado para las notificaciones; **línea de firma** de 1 px en tinta sobre el nombre del firmante; el certificado dibujado lleva un marco doble (1.5 px y 0.5 px). Las únicas formas circulares son el sello, el avatar con la inicial y el número de paso de la landing (círculo con trazo de 2 px en tinta).

### Named Rules
**La Regla del Filete Doble.** Toda página del panel y de la plataforma abre con su título sobre un filete doble de 3 px en tinta, como la cabecera de un certificado impreso. Es la firma estructural del sistema: no se reemplaza por una sombra ni por un fondo de color.

## Components

### Buttons
Rectangulares, firmes y sin adornos: el botón de un formulario técnico.
- **Shape:** esquina de documento (4 px); alto mínimo de 38 px en el panel y de 48 px en la landing.
- **Primario:** fondo de acción (`--acento` de la empresa en el panel; azul tinta de firma en las superficies de Certinube), texto blanco, 600 a 0.875rem (700 a 1rem en la landing). En la landing lleva un canto inferior.
- **Marca (panel):** fondo `--primario` de la empresa con texto en tinta, para "Emitir certificado" en el índice.
- **Suave:** hoja blanca con filete y texto en tinta; al pasar el cursor, banda `superficie-2` y un filete más oscuro.
- **Peligro:** hoja blanca con texto y filete rojo anulado; al pasar el cursor, fondo `anulado-fondo`. Es la acción por defecto del diálogo de confirmación.
- **Hover / Focus / Active:** en el panel, el hover aclara con `filter: brightness(1.05–1.1)`; en la landing oscurece a `firma-hover`. El foco es un anillo de 2 px en el color de acción con 2 px de separación (3 px en la landing). Al presionar baja 1 px. Deshabilitado: opacidad .5.
- **Chico:** 30 px de alto, 0.35rem × 0.7rem, 0.8125rem.

### Chips
Las **etiquetas de estado** son el sello de goma en pequeño.
- **Style:** filete de 1 px y fondo tenue del estado, versalitas de 0.6875rem en peso 700 con 0.06em, esquina de 3 px y sin salto de línea. Pueden llevar un ícono delante.
- **Variantes:** válido (verde), anulado (rojo), atención (ámbar, filete #E6CFA6), neutra (banda gris con texto acero, para "Con sello de tiempo" y "Sin firma digital").

### Cards / Containers
- **Tarjeta:** hoja blanca, filete de 1 px en `linea`, esquina de 6 px, sin sombra. Su cabecera es una banda `superficie-2` con el título en versalitas (700, 0.75rem, 0.08em) y un filete inferior; el cuerpo lleva 1.25rem de padding (1rem en móvil).
- **Hoja de verificación:** hoja blanca con la sombra "Hoja" (sin borde), esquina de 6 px y `overflow: hidden`, para que el veredicto y la franja de acción queden recortados en las esquinas.
- **Estado vacío:** centrado, ícono en acero claro, título de 1rem y una línea de texto de 46ch como máximo que dice qué hacer.

### Inputs / Fields
- **Style:** rótulo en versalitas sobre el campo; campo blanco con filete de 1 px, esquina de 4 px, alto mínimo de 40 px y texto de 0.9375rem. El placeholder va en #8A939B.
- **Hover:** el filete se oscurece a #AEB6BD.
- **Focus:** el filete pasa al color de acción, con un halo de 3 px del mismo color al 18 % (`color-mix`). No se usa `outline`.
- **Error:** filete rojo anulado (`aria-invalid`) y mensaje de 0.8125rem en rojo debajo.
- **Pista:** texto de 0.8125rem en acero entre el rótulo y el campo.

### Navigation
- **Índice lateral (panel):** banda `superficie-2` de 248 px. Arriba, el logo o monograma de la empresa con su nombre (hasta dos líneas) y el botón "Emitir certificado" en su color. Ítems de 0.875rem en peso 500 y color acero, con ícono en acero claro. Hover: fondo #E9EBE8 y texto en tinta. Activo (`aria-current`): una hoja blanca pequeña con la sombra "Ítem activo", texto en 600 y el ícono en el color de acción. Los grupos ("Administración") van en versalitas. Al pie, usuario y rol, "Salir" y la firma de Certinube separada por un filete interior.
- **Cabecera de plataforma:** blanca, símbolo de Certinube con "Panel de plataforma" en versalitas; el ítem activo lleva un subrayado de 2 px en tinta.
- **Cabecera de la landing:** fija, papel al 92 % con desenfoque de 8 px, logotipo (símbolo + "Certinube" en 800), cinco enlaces en acero y el botón "Solicitar demostración" (se reduce a "Demostración" en móvil). La navegación desaparece por debajo de 1020 px.

### Tablas de resultados
- Cabecera en versalitas sobre banda `superficie-2` con filete inferior; filas separadas por filete interior; 0.72rem × 1.25rem de padding por celda (1rem lateral en móvil); hover #FAFAF8. La última fila no lleva filete.
- **Pendiente conocido (no bloqueante):** en la tabla de archivos, los nombres largos de documento cortan en cualquier carácter (`overflow-wrap: anywhere` con recorte a dos líneas), así que el salto puede caer dentro de un número (por ejemplo "…00001 / 7.pdf").

### Ficha (etiqueta / valor)
El acta del certificado. Una tabla de dos columnas: el rótulo en versalitas y acero claro (40 % del ancho, 36 % en móvil) y el valor en tinta a 0.875rem. Las filas se separan con filete interior y el valor corta en cualquier carácter. Se usa en la verificación, en el certificado dibujado y en la lectura de la landing (allí como `dl` con el valor alineado a la derecha).

### Sello de estado (signature)
Un sello de goma circular en SVG (viewBox 120): anillo exterior de 2.5 px, anillo interior de 1 px, círculo central de 1.5 px y el texto del borde sobre un `textPath` (Libre Franklin 700, 9.2 px, ajustado a la circunferencia con `textLength`). En el centro lleva un check (válido), una X (anulado) o un "?" (no registrado). Toma `currentColor`: verde, rojo o ámbar. Se estampa girado −9° y en la verificación entra con la animación "estampar" (0.42 s: escala de 1.35 a 1 y giro de −16° a −9°). Tamaños: 104 px en la verificación (84 px en móvil), 52–56 px en la lectura de la landing, 68 px en azul tinta de firma y a opacidad .85 sobre el certificado dibujado, con el texto de la empresa emisora.

### Veredicto
La cabecera de la hoja de verificación: fondo tenue del estado, texto del estado y filete doble de 3 px en `currentColor` debajo. El título del veredicto va a la izquierda y el sello a la derecha. La bajada va en tinta, con un máximo de 34ch.

### Línea de firma
Un filete de 1 px en tinta sobre el nombre del firmante (en tinta, 600), con el detalle en acero a 0.8125rem, como el pie de un certificado impreso.

### Símbolo de Certinube
El patrón de posición de un código QR: un cuadrado de 27 unidades con esquina de 4 y trazo de 3 en `currentColor`, con un cuadro central relleno de `--marca-punto` (el `--primario` de la empresa en su panel; #1F4E8C en las superficies de Certinube). Firma al pie del índice y de la verificación en acero claro, a 0.75–0.8125rem.

### Avisos, notificaciones y modal
- **Aviso:** fondo tenue del estado, filete del estado y esquina de 4 px, con ícono al inicio.
- **Notificación:** hoja blanca, filete superior de 3 px en el color del estado (acción para info) y sombra "Elevada" con su filete de 1 px incluido en la propia sombra, sin borde aparte. Aparece arriba a la derecha (abajo, a lo ancho, en móvil) y se cierra sola a los 5 s (8 s si es error). Reemplaza a `alert()`.
- **Modal de confirmación:** hoja de 440 px con filete superior de 3 px en tinta y sombra "Elevada", sobre un velo en tinta al 45 %; acciones alineadas a la derecha, con peligro como acción por defecto. Reemplaza a `confirm()`.

### Movimiento
Curva única `cubic-bezier(.2,.8,.2,1)`. Los cambios de estado duran 0.1–0.15 s. Entradas: modal 0.2 s, notificación 0.2 s, sello 0.42 s; en la landing, el barrido del QR dura 1.1 s y la lectura emerge en 0.6 s tras 1.35 s. Con `prefers-reduced-motion` las animaciones se anulan.

## Do's and Don'ts

### Do:
- **Do** abrir cada página del panel con título y acciones sobre un filete doble de 3 px en tinta.
- **Do** escribir todo rótulo, cabecera de tabla y etiqueta de ficha en versalitas pequeñas (0.6875rem, 600, 0.08em) en acero o acero claro.
- **Do** usar el color de la empresa (`--acento`, `--primario`) para la acción dentro de su panel, y el azul tinta de firma (#1F4E8C) solo en la landing, la plataforma y la página de empresa inexistente.
- **Do** reservar el verde válido y el rojo anulado para el estado del certificado y el resultado de las acciones.
- **Do** mostrar el estado con el sello circular y las etiquetas de goma, siempre acompañados de texto.
- **Do** mantener `tabular-nums` en todo el texto y usar Source Code Pro solo para códigos, series y huellas.
- **Do** separar superficies con filete de 1 px y cambio tonal; elevar solo la hoja, con la sombra que trae su propio filete.
- **Do** tratar de "usted" en todo lo que ven prospectos y clientes finales (landing, verificación, mensajes de venta). El panel interno conserva el "tú" con el que fue escrito; cambiarlo es una **decisión abierta** que depende del dueño.
- **Do** mantener los planes de la landing sin precios: se nombran por la firma que incluyen y el precio se envía con la demostración.

### Don't:
- **Don't** usar verde ni rojo como decoración, color de marca o acento de sección.
- **Don't** poner el azul de Certinube como color de acción dentro del panel de una empresa.
- **Don't** combinar un borde con una sombra ancha en la misma superficie.
- **Don't** redondear más de 6 px una superficie de documento, ni usar formas de píldora.
- **Don't** usar la monoespaciada para títulos, rótulos, botones o cifras comunes.
- **Don't** componer con tarjetas de ícono en rejilla, degradados ni capturas dentro de una laptop.
- **Don't** publicar precios en la landing.
- **Don't** inventar testimonios, logos de clientes ni cifras: la única prueba social es "una empresa del rubro con más de 900 certificados en la nube".
