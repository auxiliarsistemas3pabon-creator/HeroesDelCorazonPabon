# Manual de usuario — Héroes del Corazón

Versión: 27 de noviembre de 2026 · Versión en PDF: [Manual de usuario - Heroes del Corazon.pdf](Manual%20de%20usuario%20-%20Heroes%20del%20Corazon.pdf)

## Contenido

1. [Introducción](#1-introducción)
2. [Requisitos y acceso](#2-requisitos-y-acceso)
3. [Iniciar y cerrar sesión](#3-iniciar-y-cerrar-sesión)
4. [Roles y permisos](#4-roles-y-permisos)
5. [Uso de la aplicación paso a paso](#5-uso-de-la-aplicación-paso-a-paso)
6. [Administración (solo Superadministrador)](#6-administración-solo-superadministrador)
7. [Seguridad y buenas prácticas](#7-seguridad-y-buenas-prácticas)
8. [Preguntas frecuentes y solución de problemas](#8-preguntas-frecuentes-y-solución-de-problemas)
9. [Glosario y soporte](#9-glosario-y-soporte)

## 1. Introducción

Héroes del Corazón es la plataforma web de la clínica para las evaluaciones internas del personal: se crean formularios, se programan por área, los colaboradores evalúan a sus compañeros y se autoevalúan, y los coordinadores consultan los resultados.

Este manual explica, paso a paso, cómo usar cada pantalla según el rol de la cuenta. Está escrito para el personal de la clínica que usa la aplicación en el día a día; no requiere conocimientos técnicos.

| Si usted es… | Lea primero |
| --- | --- |
| Colaborador | Secciones 2, 3, 5.1 y 5.2 |
| Coordinador | Secciones 2, 3, 4 y todo el capítulo 5 |
| Superadministrador | Todo el manual, en especial el capítulo 6 |

Los nombres de botones y menús se escriben en **negrita**, tal como aparecen en pantalla.

## 2. Requisitos y acceso

La aplicación se abre desde cualquier computador, tablet o celular conectado a la red de la clínica, en la dirección **https://172.16.16.154:5173/admin/login**. No funciona por fuera de la red interna. Las pantallas se acomodan solas al tamaño del dispositivo.

Muchas personas pueden usar la aplicación al mismo tiempo, cada una con su propia cuenta y desde su propio equipo; la sesión de una no afecta a las demás.

**Acceso del Superadministrador**

| Usuario | Nombre | Contraseña |
| --- | --- | --- |
| 1098765432 | Jairo Cuastumal | La entrega Sistemas en persona |

| Requisito | Detalle |
| --- | --- |
| Navegador | Google Chrome o Microsoft Edge actualizados (también Firefox). En tablets y celulares, el navegador del dispositivo. |
| Dispositivo | Computador, tablet o celular conectado a la red de la clínica. |
| Tipo de ventana | Ventana **normal**. Las ventanas privadas, de incógnito o InPrivate están bloqueadas. |
| Certificado de la clínica | Instalado una sola vez en cada equipo (ver 2.1). |
| Cuenta | Usuario y contraseña entregados por el superadministrador. El usuario suele ser el número de documento. |

### 2.1 Instalar el certificado de la clínica (una vez por equipo)

La conexión va cifrada con un certificado propio de la clínica. Si el equipo no lo tiene instalado, el navegador muestra **"La conexión no es privada"** y no se debe continuar.

1. Pida a Sistemas los archivos **ca.crt** e **instalar-ca.ps1** y guárdelos juntos en una carpeta.
2. En esa carpeta, abra PowerShell y ejecute: `powershell -ExecutionPolicy Bypass -File .\instalar-ca.ps1`
3. Si Windows pregunta si desea instalar el certificado **"Heroes del Corazon - CA Intranet"**, responda **Sí**.
4. Cierre por completo el navegador y vuelva a abrirlo.
5. Entre a la dirección de la aplicación: debe aparecer el candado en la barra de direcciones.

Sin permisos de administrador, el certificado queda instalado solo para el usuario de Windows que ejecutó el paso 2; cada usuario del equipo debe repetirlo.

### 2.2 Crear un acceso directo

Con la página de inicio de sesión abierta, use el menú del navegador → **Guardar y compartir** → **Crear acceso directo** (Chrome) o agréguela a **Favoritos** con Ctrl + D. Así no tendrá que escribir la dirección cada vez.

## 3. Iniciar y cerrar sesión

### 3.1 Iniciar sesión

1. Abra **https://172.16.16.154:5173/admin/login** en una ventana normal del navegador.
2. Espere unos segundos mientras aparece **"Verificando navegador…"**; los campos se habilitan solos (máximo 5 segundos).
3. Escriba su **Usuario** (normalmente su número de documento) y su **Contraseña**. El ícono del ojo muestra u oculta la contraseña.
4. Pulse **Iniciar sesión**.

Al entrar, el Coordinador y el Superadministrador llegan al **Dashboard**; el Colaborador llega a **Evaluar**.

### 3.2 Primer ingreso: cambio obligatorio de contraseña

Toda cuenta nueva recibe una contraseña inicial común. Por eso, en el primer ingreso la aplicación solo muestra la pantalla **Cambia tu contraseña** y no deja usar nada más hasta completarla.

1. En **Contraseña inicial**, escriba la contraseña que le entregó el superadministrador.
2. Escriba la **nueva contraseña** y repítala en la confirmación.
3. Pulse el botón para guardar. Verá el aviso **"Contraseña actualizada."**

La nueva contraseña debe tener **mínimo 8 caracteres**, no puede ser solo números, ni una contraseña muy común, ni la contraseña inicial.

### 3.3 Cambiar la contraseña cuando quiera

1. Pulse el **ícono de llave** en la barra superior (**Cambiar contraseña**).
2. Escriba su **Contraseña actual**, la nueva y su confirmación.
3. Guarde. Las sesiones abiertas en **otros equipos** se cierran automáticamente; la del equipo actual sigue activa.

### 3.4 Olvidé mi contraseña

La pantalla de inicio no tiene opción de recuperación. Pida al **Superadministrador** que le asigne una contraseña nueva (ver 6.1). Si le asigna la contraseña inicial, al entrar deberá cambiarla, como en 3.2; si no, cámbiela usted mismo apenas entre (3.3).

### 3.5 Cerrar sesión

- **Manual:** pulse el botón **Salir** (arriba a la derecha). Hágalo siempre al terminar, sobre todo en equipos compartidos.
- **Por inactividad:** tras **15 minutos** sin usar la aplicación, la sesión se cierra sola. Al volver verá el aviso *"Tu sesión se cerró por 15 minutos de inactividad. Vuelve a ingresar."* La actividad en cualquier pestaña de la aplicación cuenta para todas, y **ver un video del material de apoyo también cuenta como actividad**: la sesión no se cierra mientras el video se está reproduciendo.

Mientras usted la siga usando, la sesión no se cierra por sí sola. Solo termina al pulsar **Salir**, por inactividad, si cambia su contraseña (se cierran las de los otros equipos) o si inicia sesión con la misma cuenta en más de **5 equipos** distintos: en ese caso se cierra la del equipo que lleva más tiempo sin usarse.

### 3.6 Bloqueo por intentos fallidos

Después de **5 intentos fallidos** seguidos con el mismo usuario desde el mismo equipo, el acceso queda bloqueado **1 hora**. Por seguridad, el mensaje siempre es **"Acceso no autorizado."**, sin decir si el usuario existe o si la contraseña está mal. Si necesita entrar antes, contacte a Sistemas.

## 4. Roles y permisos

Cada cuenta tiene uno de tres roles, que decide qué opciones aparecen en el menú. El rol se ve en la barra superior, junto a su nombre.

| Rol | Quién es | Qué hace |
| --- | --- | --- |
| **Colaborador** | Personal de un área | Evalúa a compañeros de su área, se autoevalúa y es evaluado por ellos. |
| **Coordinador** | Jefe o responsable de área | Crea, programa y sigue evaluaciones y consulta resultados. Además participa como colaborador: evalúa, se autoevalúa y lo evalúan los de su área. |
| **Superadministrador** | Sistemas o talento humano | Administra cuentas y carga el personal. También gestiona evaluaciones de todas las áreas. No participa en evaluaciones. |

### Opciones del menú por rol

| Opción del menú | Colaborador | Coordinador | Superadministrador |
| --- | --- | --- | --- |
| Dashboard | — | Sí | Sí |
| Resultados | — | Sí | Sí |
| Crear Evaluación | — | Sí | Sí |
| Programar evaluación (Grupales / Individuales) | — | Sí | Sí |
| Lista de evaluaciones | — | Sí | Sí |
| Tipos de calificación | — | Sí | Sí |
| Evaluar | Sí | Sí | — |
| Autoevaluación | Sí | Sí | — |
| Usuarios (Administrar / Crear usuario) | — | — | Sí |
| Cargar datos | — | — | Sí |
| Cambiar contraseña (ícono de llave) | Sí | Sí | Sí |

Un coordinador solo puede modificar los formularios y programaciones que él mismo creó. En el **Dashboard** ve el personal de **todas las áreas** de la clínica. Si alguien abre a mano una dirección que su rol no tiene, verá **"Acceso no autorizado."**

## 5. Uso de la aplicación paso a paso

Una evaluación pasa por cuatro momentos: el coordinador **crea** el formulario, lo **programa** para un área con fecha de cierre, los participantes lo **responden** y el coordinador consulta los **resultados**.

```mermaid
flowchart LR
    A["1. Crear<br/>Coordinador<br/>en «Crear Evaluación»"] --> B["2. Programar<br/>Coordinador<br/>áreas, cupo y fecha de cierre"]
    B --> C["3. Responder<br/>Colaboradores y coordinador<br/>«Evaluar» o «Autoevaluación»"]
    C --> D["4. Resultados<br/>Coordinador<br/>«Resultados» y «Dashboard»"]
    D -. "Nueva programación del mismo formulario cada periodo" .-> B
```

El formulario se crea una sola vez; cada periodo se vuelve a programar y genera una evaluación nueva, con sus propias respuestas.

### 5.1 Evaluar a compañeros (Colaborador y Coordinador)

En **Evaluar** aparecen las evaluaciones **grupales** abiertas: usted califica a personas de su misma área.

1. Entre a **Evaluar**. Verá una tarjeta por cada evaluación abierta, con su número de categorías y preguntas, la fecha de cierre y cuántas personas le faltan (**"N por evaluar"**). Las ya terminadas dicen **"Completada este mes"** y quedan al final.
2. Pulse la tarjeta de la evaluación que va a responder. Arriba verá hasta qué día puede responder.
3. En **Usuarios a evaluar**, marque las personas que va a evaluar. El texto *"Pendientes por evaluar este mes: X de Y"* le indica cuántas le faltan. Si la evaluación tiene **selección aleatoria**, el sistema ya le asignó las personas y no puede cambiarlas.
4. Debajo aparece un formulario por cada persona marcada. Marque, en cada pregunta, la opción que mejor la describa.
5. Cuando todas las personas tengan todas las preguntas respondidas, se habilita **Enviar**. Púlselo.
6. Verá *"Evaluaciones enviadas al jefe de área."* Cuando complete su cupo del mes aparece *"Evaluación realizada con éxito."*

Para volver a la lista use **← Otras evaluaciones**. Si ya eligió el máximo de personas, las demás quedan bloqueadas: desmarque una para cambiarla.

**Importante:** una evaluación enviada no se puede modificar ni borrar. Revise antes de pulsar **Enviar**.

### 5.2 Autoevaluación (Colaborador y Coordinador)

En **Autoevaluación** aparecen las evaluaciones **individuales**: usted se califica a sí mismo.

1. Entre a **Autoevaluación** y pulse la tarjeta de la evaluación abierta. Si la tarjeta dice **"Incluye material de apoyo (N)"**, primero debe ver ese material (ver 5.2.1).
2. En **Tu autoevaluación**, responda todas las preguntas.
3. Pulse **Enviar**. Verá *"Autoevaluación enviada al jefe de área."*

Si no hay ninguna abierta verá *"No hay autoevaluaciones abiertas en este momento."*

#### 5.2.1 Material de apoyo: videos y presentaciones

Algunas autoevaluaciones traen **material de apoyo** (videos o presentaciones) que se debe ver completo **antes** de responder. Mientras falte algo por ver, el formulario no aparece y en su lugar verá *"La evaluación se habilita cuando termines de ver todo el material."*

1. En el recuadro **Material de apoyo** aparece la lista, con el avance (*"Antes de responder debes ver todo el material: 0 de 2 terminado(s)"*). Cada elemento indica si es **Video** (con su duración) o **Presentación** (con su número de páginas).
2. El material se ve **en orden**: el siguiente se habilita cuando termina el anterior (los bloqueados muestran un candado).
3. Pulse **Ver video** o **Ver presentación**. El contenido se abre en una ventana encima de la pantalla.
4. **Video:** empieza solo. Puede pausarlo y retroceder, pero **no adelantarlo ni acelerarlo**. Si cierra la ventana a mitad, al volver a abrirlo continúa donde iba.
5. **Presentación:** pase las páginas con **Anterior** y **Siguiente** hasta llegar a la última. Para verla mejor use la barra de abajo:

    | Botón | Qué hace |
    | --- | --- |
    | **−** / **+** | Aleja o acerca (de 25 % a 300 %). También funciona **Ctrl + rueda del mouse**. |
    | **Ancho** | Ajusta la página al ancho de la ventana. |
    | **Página completa** | Muestra la página entera. Las diapositivas horizontales abren así. |

    Con zoom, recorra la página con las barras de desplazamiento.

6. El botón **Continuar** se habilita cuando **termina el video** o cuando **llega a la última página**. Púlselo: el material queda marcado como **Visto** y la ventana se cierra.
7. Cuando todo el material diga **Visto**, aparece *"Terminaste el material de apoyo. Ya puedes responder la evaluación."* y debajo el formulario.

Si cierra la ventana con la **X** (o la tecla Esc) antes de terminar, el material **no** queda como visto. Con **Ver de nuevo** puede repasar un material ya terminado.

**Importante:** el sistema comprueba que el tiempo de visualización sea real. Si el video no se vio completo, al pulsar **Continuar** verá *"Termina de ver el material completo antes de continuar."*

### 5.3 Escalas de calificación

Cada formulario usa una sola escala, que se indica arriba de las preguntas.

| Escala | Opciones (de menor a mayor) |
| --- | --- |
| Cuantitativa 1 a 5 | 1, 2, 3, 4, 5 |
| Cuantitativa 1 a 10 | 1 a 10 |
| Cualitativa | Malo, Regular, Bueno, Muy bueno, Excelente |
| Desempeño o cumplimiento | Crítico, Deficiente, Aceptable, Bueno, Excelente |
| Calidad del servicio | Mala, Regular, Buena, Muy buena, Excelente |
| Riesgo clínico o técnico | Muy bajo, Bajo, Moderado, Alto, Crítico |
| Cumplimiento de requisitos | No cumple, Cumple parcialmente, Cumple totalmente, No aplica |

En la escala de cumplimiento, **No aplica** no cuenta para el promedio. Además de estas, los coordinadores pueden crear sus propias escalas en **Tipos de calificación** (5.9).

### 5.4 Crear una evaluación (Coordinador y Superadministrador)

El formulario es la plantilla con las preguntas. Crearlo **no** lo muestra a nadie: queda visible solo cuando se programa (5.5).

1. Entre a **Crear Evaluación** y pulse **Crear evaluación**.
2. Escriba el **nombre** de la evaluación.
3. Elija el **Tipo de calificación** (ver 5.3). No se puede cambiar después.
4. Escriba el nombre de la primera **categoría** (un grupo de preguntas, por ejemplo "Trabajo en equipo") y sus **preguntas**. Use **+ Añadir pregunta** y **+ Añadir categoría** para agregar más; **Quitar** y **Quitar categoría** para borrar.
5. Pulse **Guardar evaluación**.

En la lista de esta pantalla, cada evaluación muestra sus categorías, preguntas y estado (**Disponible** o **Cerrada**), con tres botones:

| Botón | Qué hace |
| --- | --- |
| **Editar** | Cambia el nombre, las categorías y las preguntas. Una categoría o pregunta que ya tiene respuestas no se borra: se **desactiva**, para conservar el historial. |
| **Cerrar / Habilitar** | Cierra la evaluación para que nadie más responda, o la vuelve a abrir. |
| **Eliminar** | Borra la evaluación con sus categorías y preguntas, previa confirmación. Solo es posible si aún no tiene respuestas. |

Una evaluación **cerrada** solo la puede editar, reabrir o eliminar el Superadministrador. Si se cerró porque pasó su fecha, para reabrirla hay que cambiar la fecha de cierre (5.6).

### 5.5 Programar una evaluación (Coordinador y Superadministrador)

Programar publica una **copia independiente** del formulario para un periodo y unas áreas. Cada vez que guarda se crea una evaluación nueva; el formulario original no cambia, así que puede reutilizarlo cada mes.

1. Entre a **Programar evaluación** y elija **Grupales** (los participantes se evalúan entre sí) o **Individuales** (autoevaluación).
2. **Selecciona una evaluación**: elija el formulario creado en 5.4.
3. **Área(s) a evaluar**: marque las áreas, o **Todas las áreas**. Cada persona solo evalúa a gente de su propia área.
4. **Usuarios que van a evaluar**: deje marcado **Todos los colaboradores de las áreas seleccionadas** o desmárquelo y elija personas concretas.
5. Solo en individuales — **Material de apoyo (opcional)**: si quiere que cada persona vea un video o una presentación antes de autoevaluarse, pulse **Agregar videos o presentaciones** y elija los archivos (ver 5.5.1).
6. **Fecha de cierre**: la evaluación queda abierta hasta el final de ese día (12:00 de la noche).
7. Solo en grupales:
    1. **Selección de usuarios**: **Selección manual** (cada quien elige a quién evaluar) o **Selección aleatoria** (el sistema asigna las personas y no se pueden cambiar).
    2. **Usuarios**: cuántas personas debe evaluar cada participante. El máximo es el tamaño del grupo menos 1.
8. Pulse **Crear evaluación programada**. Verá *"Nueva evaluación programada: «…»"*, y la evaluación aparece de inmediato a los participantes.

La pantalla se acomoda al dispositivo: en computador las áreas y los colaboradores se muestran en varias columnas; en tablet y celular, en menos columnas, y el botón **Crear evaluación programada** ocupa todo el ancho.

#### 5.5.1 Subir material de apoyo

| Tipo | Formatos aceptados |
| --- | --- |
| Videos | MP4, MOV, AVI, WMV, MKV, WebM, 3GP, MPEG, FLV, TS y otros |
| Presentaciones | PowerPoint (PPT, PPTX, PPS, PPSX, POT, POTX), Impress (ODP), Keynote (KEY) y PDF |

- Hasta **10 archivos** por evaluación, de máximo **500 MB** cada uno.
- Cada archivo se guarda **en su formato original** (un PowerPoint sigue siendo PowerPoint). Cuando el navegador no puede mostrarlo tal cual, el servidor prepara aparte una vista para verlo dentro de la aplicación; en la lista verá **"Se conserva en PPTX"** (o el formato que corresponda).
- Antes de guardar puede quitar un archivo con la **X**.
- Al pulsar **Crear evaluación programada**, la aplicación primero crea la evaluación y después sube los archivos uno por uno (*"Subiendo material 1 de 2…"*). Los videos grandes o los formatos que hay que preparar pueden tardar unos minutos: **no cierre la página** mientras tanto.
- Si un archivo no se pudo subir, verá *"La evaluación «…» se creó, pero no se pudo subir «archivo»…"*. La evaluación ya existe: quite o cambie ese archivo y pulse otra vez el botón. Solo se suben los que faltan; **no** se crea una evaluación repetida.

**Recomendación para presentaciones de PowerPoint:** si usa fuentes especiales (por ejemplo "Inter" o "Montserrat"), guárdela con las fuentes incrustadas: en PowerPoint, **Archivo → Opciones → Guardar → Incrustar fuentes en el archivo**. Así la vista en la aplicación se ve igual que en PowerPoint. Sin las fuentes, los textos pueden verse más anchos o encimados.

### 5.6 Lista de evaluaciones: seguimiento

**Lista de evaluaciones** muestra todas las evaluaciones programadas con su tipo (**Grupal** o **Individual · autoevaluación**), área, fecha de cierre, estado y avance: **Evaluaciones programadas**, **Evaluaciones realizadas** y **Evaluaciones pendientes**.

En **Acciones**:

- **Ver detalle** — muestra las categorías, las preguntas y quién evaluó a quién. **Ocultar detalle** lo cierra.
- **Editar programación** — cambia áreas, personas, fecha de cierre y cantidad. No está disponible cuando la programación ya no tiene evaluaciones pendientes.
- **Cerrar evaluación** — la cierra antes de su fecha.

### 5.7 Resultados

**Resultados** muestra el promedio de cada persona evaluada, por categoría y en general.

1. Elija el **tipo de programación**: **Grupal** (por defecto) o **Individual (autoevaluación)**.
2. Filtre, si lo necesita, por **Área**, **Persona evaluada**, **Cargo**, **Evaluación** y rango de **fechas**. **Limpiar filtros** los quita todos.
3. Revise la tabla: en escalas cualitativas cada promedio trae su resultado en palabras (por ejemplo, 2.8 → "Bueno").
4. Pulse **Detalle** en una fila para ver, una por una, las evaluaciones que recibió esa persona.
5. Pulse **Descargar Excel** para guardar la tabla en un archivo **Resultados - (evaluación).xlsx**.

### 5.8 Dashboard

El **Dashboard** es la pantalla de inicio del Coordinador y del Superadministrador. Arriba muestra tres indicadores: **Personal**, **Áreas** y **Personas evaluadas**, contando el personal de **todas las áreas** de la clínica (no solo la del coordinador). Debajo, un gráfico de barras con el **promedio por categoría**, que se filtra por área, persona, cargo, evaluación y fechas.

Los datos se actualizan solos cuando alguien envía una evaluación, sin recargar la página. Si no hay respuestas todavía verá *"Aún no hay respuestas para tus evaluaciones."*

### 5.9 Tipos de calificación (Coordinador y Superadministrador)

Si ninguna escala de 5.3 sirve, cree la suya. Queda disponible de inmediato en **Crear Evaluación → Tipo de calificación**.

1. Entre a **Tipos de calificación**.
2. En **Nuevo tipo de calificación**, escriba el **Nombre** (por ejemplo, "Nivel de satisfacción").
3. Escriba los **niveles de menor a mayor**, uno por casilla. Use **+ Agregar nivel**, **Quitar**, y las flechas **↑ ↓** para cambiar el orden. Se permiten entre 2 y 10 niveles; el primero vale 1, el segundo 2, y así sucesivamente.
4. Si lo necesita, marque **Incluir la opción «No aplica»**: esa respuesta no cuenta para el promedio.
5. Pulse **Guardar tipo de calificación**.

En **Tipos creados** aparecen las escalas creadas, con sus niveles. **En uso** indica que alguna evaluación ya la utiliza. Con **Quitar**:

- Si ninguna evaluación la usa, se borra.
- Si alguna la usa, se **desactiva**: deja de ofrecerse para evaluaciones nuevas, pero las que ya la usan se siguen viendo igual.

Un coordinador solo puede quitar las escalas que él creó; el Superadministrador, cualquiera. En Resultados, los promedios de estas escalas se muestran con el nombre del nivel más cercano.

## 6. Administración (solo Superadministrador)

El Superadministrador da de alta al personal, asigna roles, inhabilita cuentas y asigna contraseñas. Todas las cuentas nuevas reciben la **contraseña inicial** de la clínica y deben cambiarla en su primer ingreso (3.2).

### 6.1 Administrar usuarios

En **Usuarios → Administrar usuarios** aparece la tabla de cuentas con **Usuario**, **Nombre**, **Área**, **Cargo**, **Rol**, **Estado** y **Acciones**. Use **Buscar por nombre, documento o cargo** para encontrar una persona.

| Para… | Haga esto |
| --- | --- |
| Cambiar el rol | Elija el nuevo rol en la lista de la columna **Rol**. Se guarda al instante: *"Rol actualizado."* |
| Bloquear una cuenta (retiro, licencia) | Pulse **Inhabilitar**. La persona ya no puede entrar y la fila muestra **Inhabilitado**. Siempre debe quedar al menos un Superadministrador activo. |
| Asignar una contraseña (olvido) | Pulse **Cambiar contraseña**, escriba la nueva dos veces y pulse **Guardar contraseña**. Se cierran todas las sesiones abiertas de esa cuenta. |
| Eliminar una cuenta (registro por error, duplicado) | Pulse **Quitar** y confirme. No se puede deshacer. No se permite quitar su propia cuenta, el último Superadministrador activo ni a alguien con evaluaciones registradas (en ese caso use **Inhabilitar**, para conservar el historial). |

Para que la persona esté obligada a elegir su propia clave, asígnele la **contraseña inicial**: en su siguiente ingreso verá la pantalla de cambio obligatorio. Entregue la contraseña en persona, nunca por correo ni chat.

La pantalla no permite reactivar una cuenta inhabilitada; para hacerlo, contacte a Sistemas.

### 6.2 Crear un usuario

1. Entre a **Usuarios → Crear usuario**.
2. Llene **Documento (usuario)** (con este número inicia sesión), **Rol**, **Nombres**, **Apellidos**, **Área** (elija una existente o escriba una nueva) y **Cargo**.
3. Pulse **Crear usuario**. Verá *"Usuario … creado como … Inicia sesión con su documento y la contraseña inicial"*.

Roles disponibles: **Colaborador**, **Coordinador (también evalúa y es evaluado)** y **Superadministrador**. Los Superadministradores solo se crean así, uno a uno.

### 6.3 Cargar personal desde Excel

Para dar de alta a muchas personas a la vez use **Cargar datos**.

1. Pulse **Descargar plantilla** para obtener **Plantilla cargar personal.xlsx**.
2. Llene la hoja **Personal**, una persona por fila. La hoja **Instrucciones** trae ejemplos y no se carga.
3. En **Archivo**, pulse **Elegir archivo** y seleccione el Excel (.xlsx, máximo 5 MB).
4. Pulse **Guardar personal**.
5. Revise el **Resultado de la carga**: personas creadas y **Filas con problemas (no se cargaron)** con su motivo. Corrija esas filas y vuelva a cargar solo ellas.

| Columna | ¿Obligatoria? | Ejemplo |
| --- | --- | --- |
| Número de documento | Sí | 1098765432 |
| Nombres | Sí | Daniela Fernanda |
| Apellidos | No | Rojas Pérez |
| Área | Sí | Enfermería |
| Cargo | Sí | Enfermera profesional |
| Rol | No | Colaborador o Coordinador. Vacío = Colaborador |

Si un documento ya existe, esa fila se omite: no se duplica ni se actualiza (tampoco su rol ni su contraseña). Para cambiar datos de alguien ya registrado use 6.1.

### 6.4 Panel técnico de Django

Sistemas dispone de un panel técnico en **https://172.16.16.154:5173/django-admin/**, con una cuenta de superusuario aparte. Desde allí se consulta el **registro de auditoría** (quién hizo qué, cuándo y desde qué equipo). Ese registro no se puede editar ni borrar. El panel es solo para el personal de Sistemas.

## 7. Seguridad y buenas prácticas

La plataforma guarda información sensible del personal. Estas reglas protegen su cuenta y los datos de la clínica.

- **Su contraseña es personal.** No la comparta ni la anote a la vista. Nadie de Sistemas se la pedirá.
- **Cierre sesión** con **Salir** al terminar, sobre todo en equipos compartidos.
- **Verifique el candado** en la barra de direcciones. Si el navegador dice "La conexión no es privada", no escriba su contraseña y avise a Sistemas.
- **No use ventanas privadas o de incógnito**: están bloqueadas.
- **No guarde la contraseña** en el navegador de un equipo compartido.
- **Exporte con cuidado**: los Excel de resultados contienen datos personales. Guárdelos solo en carpetas autorizadas y bórrelos cuando ya no los necesite.
- **Todo queda registrado**: cada acción (crear, programar, enviar, cambiar roles o contraseñas) se guarda con usuario, fecha y equipo de origen.

- **Material de apoyo**: suba solo archivos de la clínica autorizados para el personal. Los archivos solo se pueden abrir desde la aplicación, con sesión iniciada, y cada colaborador ve únicamente el material de las evaluaciones de su área.

La aplicación también se protege sola: bloquea tras 5 intentos fallidos, cierra la sesión tras 15 minutos de inactividad y cierra las sesiones de otros equipos cuando usted cambia su contraseña.

## 8. Preguntas frecuentes y solución de problemas

| Lo que ve o le pasa | Causa probable | Qué hacer |
| --- | --- | --- |
| "La conexión no es privada" | El equipo no tiene el certificado de la clínica. | Instale el certificado (2.1). No continúe sin él. |
| La página no carga o tarda y falla | Equipo fuera de la red de la clínica, o el servidor apagado. | Revise el cable o la red; si a sus compañeros tampoco les abre, avise a Sistemas. |
| "Acceso no autorizado." al iniciar sesión | Usuario o contraseña incorrectos, cuenta inhabilitada o bloqueo por 5 intentos. | Revise Mayúsculas y el usuario (su documento). Si persiste, espere 1 hora o pida ayuda al Superadministrador. |
| "Acceso no autorizado." dentro de la aplicación | Abrió una dirección que su rol no tiene, o una dirección sin /admin/. | Use el menú. La dirección correcta empieza por https://172.16.16.154:5173/admin/ |
| "No se permite el acceso desde una ventana privada o de incógnito" | Abrió la app en una ventana privada. | Abra una ventana normal del navegador. |
| Se queda en "Verificando navegador…" | Equipo lento. | Espere hasta 5 segundos; si no se habilita, recargue con F5. |
| "Tu sesión se cerró por 15 minutos de inactividad" | Pasaron 15 minutos sin uso. | Vuelva a iniciar sesión. Lo que no había enviado se pierde. |
| Solo veo la pantalla "Cambia tu contraseña" | Es su primer ingreso o le asignaron la contraseña inicial. | Cámbiela (3.2). |
| "No hay evaluaciones abiertas en este momento." | Su coordinador aún no programó una, ya cerró, o no incluye su área. | Consulte a su coordinador. |
| El botón Enviar no se activa | Falta responder alguna pregunta o elegir todas las personas del cupo. | Revise que cada persona tenga todas las preguntas marcadas. |
| "No hay usuarios disponibles de tu área para evaluar" | Ya evaluó a todos los posibles o su área no tiene más personas. | Consulte a su coordinador. |
| "El servidor no está disponible en este momento" | El servidor se está reiniciando. | Espere unos segundos e intente de nuevo. |
| "No se pudo cargar esta página" | Corte momentáneo de red. | Pulse **Recargar**. |
| "La evaluación se habilita cuando termines de ver todo el material." | La autoevaluación tiene material de apoyo pendiente. | Vea cada video y presentación y pulse **Continuar** en cada uno (5.2.1). |
| El botón **Continuar** no se activa | El video no ha terminado o no ha llegado a la última página. | Termine el video o pase hasta la última página con **Siguiente**. |
| "Termina de ver el material completo antes de continuar." | El video no se vio completo. | Vuelva a abrirlo y véalo hasta el final. |
| El video no carga o se detiene | Red lenta o sesión vencida. | Cierre la ventana del video y vuelva a abrirlo: continúa donde iba. |
| En la presentación los textos se ven encimados o más anchos | La presentación usa una fuente que no viene incrustada en el archivo. | El coordinador debe guardarla con las fuentes incrustadas (5.5.1) y volver a subirla, o pedir a Sistemas que instale esa fuente. |
| "Tipo de archivo no permitido…" al subir material | El archivo no es un video ni una presentación. | Use uno de los formatos de 5.5.1. |
| "El PDF está protegido con contraseña…" | El PDF tiene contraseña de apertura. | Guárdelo sin contraseña y vuelva a subirlo. |
| "El archivo supera el máximo de 500 MB." | El archivo es demasiado grande. | Comprima el video o divídalo en partes. |
| "La evaluación «…» se creó, pero no se pudo subir «…»" | Falló la subida de un archivo. | Quite o cambie ese archivo y pulse otra vez el botón (5.5.1). |

**¿Puedo corregir una evaluación ya enviada?** No. Las respuestas se guardan como historial y no se editan. Si hubo un error grave, informe a su coordinador.

**¿Puedo usar la app desde una tablet o un celular?** Sí. Las pantallas se acomodan al tamaño del dispositivo. El equipo debe estar conectado a la red de la clínica y tener instalado el certificado; para instalarlo en una tablet o un celular, consulte a Sistemas.

**¿Pueden varias personas usar la aplicación al mismo tiempo?** Sí. Cada persona entra con su propia cuenta desde su equipo y su sesión solo se cierra por inactividad, al pulsar **Salir** o en los casos de 3.5.

**¿Quién ve mis respuestas?** El coordinador y el Superadministrador, en **Resultados** y **Lista de evaluaciones**. Los colaboradores no tienen pantalla de resultados.

## 9. Glosario y soporte

| Término | Significado |
| --- | --- |
| Evaluación (formulario) | Plantilla con categorías y preguntas, creada en **Crear Evaluación**. |
| Categoría | Grupo de preguntas dentro de una evaluación, por ejemplo "Comunicación". |
| Pregunta (criterio) | Aspecto que se califica con la escala de la evaluación. |
| Tipo de calificación (escala) | Conjunto de opciones con que se responde cada pregunta. Hay escalas del sistema y escalas creadas en **Tipos de calificación**. |
| Programación | Copia de una evaluación abierta para unas áreas hasta una fecha de cierre. |
| Grupal | Programación en la que los participantes evalúan a compañeros de su área. |
| Individual | Programación de autoevaluación: cada persona se califica a sí misma. |
| Cupo | Cantidad de personas que cada participante debe evaluar en una programación grupal. |
| Selección aleatoria | El sistema asigna a quién evaluar; el participante no lo elige. |
| Fecha de cierre | Último día para responder; la evaluación cierra a las 12:00 de la noche. |
| Contraseña inicial | Contraseña común de toda cuenta nueva; debe cambiarse en el primer ingreso. |
| Material de apoyo | Videos y presentaciones que el coordinador adjunta a una autoevaluación y que se deben ver completos antes de responder. |
| Vista del material | Copia que el servidor prepara para mostrar un archivo en la aplicación cuando el navegador no puede abrirlo tal cual; el archivo original se conserva sin cambios. |
| Certificado de la clínica | Archivo que permite al navegador confiar en la conexión cifrada de la intranet. |

### Soporte

| Necesita… | Contacte a |
| --- | --- |
| Que le abran o programen una evaluación, o dudas sobre resultados | Su coordinador de área |
| Crear su cuenta, cambiar su rol o asignarle contraseña | El Superadministrador |
| Instalar el certificado, problemas de conexión o errores del sistema | Sistemas |

Al reportar un problema indique: su usuario, la pantalla donde estaba, el mensaje exacto que vio (mejor con captura de pantalla) y la hora aproximada.
