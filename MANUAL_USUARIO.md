# Manual de usuario — Certinube (gestor de certificados)

Este manual explica cómo usar el sistema día a día: emitir un certificado,
organizarlo, verificarlo, y qué hacer si hay que anularlo. Está escrito para
quien opera el sistema en el día a día, no para quien lo programa.

Los nombres de botones y campos citados aquí son literales -tal como
aparecen en pantalla-, para que se puedan seguir los pasos sin adivinar.

---

## 1. Los dos procesos posibles

El sistema puede usarse de dos maneras, y **es importante saber cuál te
aplica a ti**, porque cambia cuántas veces hay que pasar el papel por la
impresora.

### Sin firma digital (como se usa hoy)

1. Se prepara el certificado con todos los datos (en el programa que ya
   usan para eso) y se **imprime**.
2. Se **firma a mano y se le pone el sello y los stickers** correspondientes.
3. Se **escanea** ese papel ya firmado.
4. Se **sube el escaneo al sistema** (sección 3 de este manual). El sistema
   le agrega el código QR automáticamente.
5. El PDF que queda en la nube ya tiene el QR, pero el papel físico
   todavía no. Se descarga el **"PDF con el QR para imprimir encima"**
   (sección 6) y se **imprime una segunda vez**, esta vez encima del papel
   ya firmado, para que el QR quede también en el documento físico.
6. Se entrega el certificado en papel, ya con el QR.

Son **tres pasadas por la impresora o el escáner** en total (imprimir los
datos, escanear la firma, imprimir el QR encima). El sistema no acorta este
proceso: lo que hace es dejar un respaldo en la nube y una forma de
verificar el certificado escaneando el QR.

### Con firma digital (si la empresa activa este plan)

1. Se prepara el certificado con todos los datos y se sube el PDF
   directamente al sistema, **sin imprimir todavía**.
2. El sistema le agrega el QR **y lo firma digitalmente**, en el mismo
   paso.
3. Si hace falta una copia en papel, se **imprime una sola vez**, ya con
   todo.

Una sola pasada por la impresora. Además, la firma digital protege el
documento: si alguien lo altera después de firmado, cualquier lector de PDF
lo detecta. Cuál de los dos niveles de firma digital tiene la empresa
(propia o acreditada por INDECOPI) se ve en **Ajustes** (sección 9).

El resto de este manual funciona igual para los dos casos, salvo donde se
indique lo contrario.

---

## 2. Entrar al sistema

1. Abrir la dirección del sistema en el navegador.
2. Si no hay una sesión iniciada, aparece la pantalla **Entrar**.
3. Escribir el **correo** y la **contraseña** de la cuenta personal, y
   presionar **Entrar**.

Cada persona tiene su propia cuenta (ver sección 8), así que cada
certificado que se emite queda registrado a nombre de quien lo subió.

**Si la contraseña no funciona:** hoy el sistema no tiene una forma de
recuperarla ni de que el administrador la restablezca desde la pantalla de
**Usuarios** -esa función todavía no existe en la interfaz-. Si alguien
olvida su contraseña, hay que pedirle a soporte que la cambie por dentro.
Conviene que cada persona anote su contraseña en un lugar seguro (o use un
gestor de contraseñas) hasta que se agregue esta función.

---

## 3. Emitir un certificado

Este es el paso central. Se hace desde el menú **Emitir**, que es también
la página de inicio.

1. En la pantalla **Emitir certificado**, hay un recuadro punteado que
   dice **"Arrastra el PDF aquí o haz clic para elegirlo"**.
2. Se suelta el PDF ahí, o se hace clic y se elige el archivo desde el
   explorador de Windows.
   - Si el certificado terminado es un solo PDF (por ejemplo, el escaneo
     ya firmado y sellado), se sube ese único archivo.
   - Si hay que combinar varias páginas sueltas en un solo certificado
     (por ejemplo, el documento principal más un anexo), se pueden
     arrastrar **varios archivos a la vez**: el sistema los une en un solo
     PDF, y el código QR se estampa sobre el **primero** de la lista.
3. Se elige la **carpeta de destino** (por ejemplo, "ESTACIONES TOTALES" o
   "CERTIFICADOS DE COLIMADOR", según el tipo de equipo).
4. Se presiona **Emitir certificado**.
5. El sistema muestra una barra de avance mientras sube el archivo y lo
   procesa. Al terminar, aparece la confirmación con:
   - El **código de verificación** y, debajo, la dirección exacta que abre
     el QR impreso ("Esta es la dirección que abre el QR impreso:").
   - **Ver el certificado**: abre el PDF ya con el QR.
   - **Descargar el QR**: descarga solo la imagen del código (PNG).
   - **PDF para imprimir encima**: descarga la hoja en blanco con el QR
     para imprimir sobre el papel ya firmado (necesario solo si se sigue
     el proceso sin firma digital, sección 1; ver también sección 6).
   - **Emitir otro**: limpia la pantalla para cargar el siguiente
     certificado sin recargar la página.

**Qué pasa con el archivo original:** el PDF que se subió no se pierde, se
guarda en la carpeta elegida ya con el QR (y la firma, si el plan la
incluye). No hace falta guardar una copia aparte del PDF sin QR.

---

## 4. Buscar y organizar certificados

Todo esto está en el menú **Certificados** (`/archivos`).

### 4.1 Ver los certificados de una carpeta

La columna de la izquierda lista las carpetas ("ESTACIONES TOTALES",
"GPS DIFERENCIALES", etc.), cada una con la cantidad de certificados que
tiene. Al hacer clic en una carpeta, la lista de la derecha muestra solo
sus certificados. **"Todos los certificados"**, arriba de la lista de
carpetas, muestra todo junto sin importar la carpeta.

Si hay muchas carpetas, se puede escribir en el campo **"Filtrar
carpetas…"** para encontrar la que se busca más rápido.

### 4.2 Buscar un certificado por nombre

En la parte de arriba de la lista hay un campo **"Buscar por nombre del
documento…"**. Escribe parte del nombre del archivo y la lista se filtra
sola, sin importar en qué carpeta esté.

### 4.3 Ordenar la lista

El selector **"Ordenar por"** permite elegir entre **Fecha** y **Nombre**.
Al lado, el botón de dirección (con la flecha) cambia entre **Descendente**
(lo más nuevo primero) y **Ascendente**.

### 4.4 Crear una carpeta nueva

1. En el panel de carpetas, presionar **Nueva**.
2. Escribir el nombre (solo letras, números, espacios y guiones).
3. Presionar **Crear carpeta**.

### 4.5 Mover un certificado a otra carpeta

1. En la fila del certificado, presionar el botón de **mover** (el ícono
   de flechas cruzadas).
2. Elegir la carpeta de destino en la lista.
3. Presionar **Mover**.

### 4.6 Eliminar un certificado o una carpeta

En la fila del certificado, presionar el botón de la **papelera**. Va a
aparecer un cuadro de confirmación explicando qué se va a perder -el
certificado deja de estar disponible y su QR impreso deja de funcionar-;
hay que confirmar ahí antes de que se borre.

Para eliminar una carpeta entera (y todos sus certificados), entrar a esa
carpeta y presionar **Eliminar carpeta**, arriba a la derecha. Esta acción
no se puede deshacer: piénsalo dos veces antes de confirmar, sobre todo si
la carpeta tiene certificados que un cliente todavía podría necesitar
verificar.

---

## 5. Verificar un certificado

Hay dos formas de verificar, según quién lo hace.

### 5.1 El cliente, escaneando el código QR

Cualquiera que escanee el QR impreso en el certificado (con la cámara del
celular) llega a una página pública -no hace falta iniciar sesión- que
muestra:

- Si el certificado es **válido** o fue **anulado**.
- El nombre del documento y el código de verificación.
- La fecha de emisión.
- Si tiene **firma digital**, y de qué tipo.
- La huella del archivo (un código único que identifica exactamente esa
  versión del PDF, para detectar si alguien lo alteró).
- Un botón para **ver el certificado** completo.

Esta página existe justamente para que un cliente, un auditor, o cualquier
tercero pueda comprobar que el certificado es genuino sin tener que
llamar a la empresa.

### 5.2 El personal, buscando el certificado en el sistema

Cualquiera con una cuenta puede encontrar el certificado en **Certificados**
(sección 4) y abrirlo con el botón **Ver**, que muestra el PDF tal como se
entregó.

---

## 6. Descargar el QR o el PDF para imprimir encima

Estas opciones están tanto en la confirmación al emitir (sección 3) como en
cada fila del listado de certificados (sección 4), donde aparecen como los
íconos de código QR e impresora:

- **Descargar el QR**: descarga solo la imagen del código QR (PNG), por si
  hace falta pegarlo o imprimirlo por separado del documento.
- **PDF para imprimir encima**: descarga una hoja en blanco con el QR ya
  puesto en la posición exacta donde va en el certificado original. Se usa
  para imprimir esa hoja **encima del papel ya firmado y sellado**, en el
  proceso sin firma digital (sección 1). Con firma digital no hace falta
  usar esto, porque el QR ya sale impreso desde el primer PDF.

**Importante:** hay que configurar bien la impresora para que el papel
entre en la misma orientación y posición que cuando se imprimió el
documento original; si no, el QR puede salir corrido o encima de otro
texto. Conviene hacer una prueba con una hoja en blanco común antes de
usar el papel del certificado.

---

## 7. Anular un certificado

Si un certificado se emitió por error o hay que invalidarlo, no hace falta
borrarlo del sistema: se puede **anular**. El archivo se mantiene, pero la
página de verificación pública (sección 5.1) va a mostrar que está
**anulado** en vez de válido, aunque el QR impreso en el papel siga
funcionando como enlace.

**Estado actual:** esta acción todavía no tiene un botón en la pantalla de
certificados -solo existe la operación por detrás-, así que hoy hace falta
pedirle a soporte que la ejecute. Si el administrador la va a necesitar
seguido (por ejemplo, cada vez que se emite un certificado de más), lo más
práctico es pedir que se agregue un botón "Anular" junto a "Eliminar" en el
listado de certificados (sección 4), reutilizando el mismo cuadro de
confirmación que ya existe para eliminar.

---

## 8. Usuarios (para el administrador)

Menú **Usuarios**, visible solo para administradores. La lista muestra a
cada persona con su rol, si tiene acceso, y la fecha de su último ingreso.

### 8.1 Agregar un usuario nuevo

1. Presionar **Agregar usuario**, arriba a la derecha.
2. Completar **Nombre**, **Correo** y una **Contraseña inicial** (al menos
   8 caracteres; la persona la usa para entrar la primera vez, y después
   puede seguir usándola -no hay forma de cambiarla desde la interfaz
   todavía, ver 8.3-).
3. Elegir el **Rol**:
   - **Operador · emite y consulta certificados.**
   - **Administrador · además gestiona usuarios y ajustes.**
4. Presionar **Agregar usuario** para guardar.

### 8.2 Cambiar el rol o quitarle el acceso a alguien

En la fila de cada persona:
- El **selector de rol** cambia entre Administrador y Operador apenas se
  elige una opción nueva (no hace falta un botón aparte para guardar).
- El botón de la derecha dice **Quitar acceso** si la persona está activa,
  o **Dar acceso** si ya se lo quitaron. No borra a la persona ni sus
  certificados emitidos: solo le impide volver a entrar.

Nadie puede quitarse el acceso a sí mismo ni cambiarse su propio rol desde
esta pantalla (el sistema lo bloquea, para que no se quede sin
administradores por accidente).

### 8.3 Sobre las contraseñas

Hoy no existe, en la interfaz, una forma de que un administrador cambie la
contraseña de otra persona ni de que alguien la recupere si la olvida (ver
la pregunta frecuente correspondiente, sección 11). Es una limitación
conocida del sistema tal como está ahora, no algo que dependa de cómo se
use.

---

## 9. Ajustes

Menú **Ajustes**, visible solo para administradores. Muestra cómo está
configurada la empresa:

- **Empresa**: nombre, dirección pública del sistema, si el acceso
  requiere usuarios con nombre.
- **Código QR**: en qué posición exacta del certificado se estampa el QR
  (se puede ajustar visualmente desde **Posición del QR** en el menú).
- **Firma digital**: si está activada, y de qué tipo (sello propio o
  acreditada por INDECOPI). Ver también la sección 1 de este manual.
- **Almacenamiento**: el bucket donde se guardan los archivos (información
  técnica, normalmente no hace falta tocarla).
- **Plan**: el plan contratado, cuántos certificados y usuarios incluye, y
  el uso del mes.

Desde **Identidad** (otro ítem del menú) se cambia el logo y los colores
que usa el sistema para esa empresa.

---

## 10. Actividad

Menú **Actividad**, visible solo para administradores. Es un registro de
quién hizo qué y cuándo: quién emitió cada certificado, quién lo anuló,
quién entró al sistema. Sirve para resolver dudas ("¿quién subió este
certificado el martes?") sin tener que preguntarle a cada persona.

---

## 11. Preguntas frecuentes

**Subí el certificado equivocado, ¿cómo lo corrijo?**
Elimínalo (sección 4.6) y vuelve a subir el correcto. Si el QR del
equivocado ya se imprimió y se entregó, mejor anúlalo (sección 7) en vez
de solo borrarlo, para que quede constancia de que ese código ya no vale.

**El cliente dice que el QR no funciona.**
Verifica primero que el certificado no haya sido eliminado (si se elimina
el archivo, el QR deja de funcionar; si solo se anula, el QR sigue
llevando a la página, pero muestra "anulado"). Si el certificado sigue
existiendo y el QR no abre nada, revisa que la impresión haya salido nítida
-un QR borroso o cortado no se puede leer con la cámara-.

**¿Puedo subir una foto en vez de un PDF?**
No: el sistema solo acepta archivos PDF. Si el certificado se armó con
fotos, hay que convertirlas a PDF antes de subirlas (la mayoría de
escáneres y apps de escaneo del celular ya entregan el archivo en PDF
directamente).

**¿Qué pasa si me equivoco de carpeta al emitir?**
No hay problema: se puede mover el certificado a la carpeta correcta
después (sección 4.5), sin tener que volver a emitirlo.

**¿El sistema me avisa si el certificado no se firmó bien?**
Si el plan incluye firma digital y por algún motivo no se pudo firmar (por
ejemplo, el certificado de la empresa venció), el sistema igual guarda el
documento con el QR, pero queda marcado como "sin firmar" en la página de
verificación. Conviene revisar **Ajustes > Firma digital** si esto pasa
seguido.

---

## 12. Glosario

- **Certificado**: el documento PDF final que se entrega al cliente, con
  el QR (y la firma digital, si aplica).
- **Código de verificación**: el identificador único de un certificado,
  visible en la página de verificación pública.
- **Firma digital**: mecanismo criptográfico que protege el PDF y
  demuestra quién lo emitió. Ver sección 1.
- **Sello propio**: firma digital emitida por la propia plataforma, sin
  pasar por una entidad acreditada por INDECOPI. Da integridad pero no
  validez legal automática (ver `SAAS.md`, sección 9, para el detalle
  técnico y legal).
- **Firma acreditada**: firma digital con el certificado que la empresa
  compró a un Prestador de Servicios de Certificación autorizado por
  INDECOPI. Tiene validez legal plena.
- **Huella del archivo**: código único (SHA-256) que identifica el
  contenido exacto de un PDF; si el archivo cambia aunque sea un carácter,
  la huella cambia por completo.
- **Anular**: marcar un certificado como no válido sin borrarlo del
  sistema.
