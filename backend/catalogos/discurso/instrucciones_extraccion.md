# Instrucciones de extracción de un lote de VETA · versión 4 (10 dic 2026)

Desde el 10 dic 2026 el discurso entra a VETA **por lote exportado** («Exportar lote» en Captura) y ya no por el
prototipo `recoleccion/` (C-61, ADR-052). Esta primera parte dice **qué entregar y en qué formato**; la segunda parte
son las reglas de criterio de la versión 3.1 (qué es afirmación, demanda y percepción), que siguen vigentes.

## Lo que trae el ZIP exportado
- `LEEME.txt` y estas instrucciones.
- `<lote_id>.txt`: el texto numerado de cada documento (`=== DOC … ===`, `TITULAR:` y `[§n]` o `[hh:mm:ss]`). El
  texto ya está anonimizado: los nombres de personas del público vienen reemplazados y los posibles nombres que nadie
  ha revisado salen como `[nombre por revisar]`; no los reconstruyas ni los copies a ningún campo (R5).
- `referencia/`: `municipios.csv` (clave de 5 dígitos y nombre), `asuntos.csv` (asuntos ya usados, para
  reutilizarlos) e `indicadores.csv` (indicadores de VETA para ligar las cifras).
- `paquete/`: la plantilla que se devuelve. Trae `manifiesto.json`, `tablas/documentos.csv`, `textos/` y
  `catalogos/` ya llenos con lo que hay en VETA. **No los cambies.**

## Equivalencias con las reglas de la segunda parte
La segunda parte no menciona el tipo `defensa` (responder a un ataque); en VETA sí existe y lleva `blanco`.

| Las reglas dicen | En VETA usa |
|---|---|
| `config/actores.csv` o `datos/lotes/actores_veta.csv` | `paquete/catalogos/actores.csv` (contendientes) y `paquete/catalogos/opciones_encuesta.csv` |
| `config/temas.csv` | `paquete/catalogos/temas.csv` |
| `config/blancos.csv` | `paquete/catalogos/blancos.csv` |
| `config/municipios.csv` | `referencia/municipios.csv` |
| `datos/extraccion/asuntos.csv` | `referencia/asuntos.csv` |
| la sección «Entrega» de la versión 3.1 | la sección «Qué se entrega» de aquí |

## Qué se entrega
Llena estas cuatro tablas en `paquete/tablas/` (CSV UTF-8 con encabezado; ya traen el encabezado correcto). Deja
vacías (solo encabezado) `propuestas.csv`, `trayectoria.csv`, `encuestas.csv`, `encuestas_resultados.csv`,
`eventos.csv` y `hallazgos.csv`. En `manifiesto.json`:
- `"leidos_sin_registros"`: la lista de `doc_id` que leíste completos y no tenían nada que registrar. **Un documento
  sin filas que no esté en esta lista sigue pendiente** y el lote no se termina.
- `"modelo"`: el nombre del modelo, si lo extrajo uno (queda en el registro de usos de IA).

VETA solo toma del archivo las cuatro tablas y esos dos datos del manifiesto: el manifiesto, los documentos, los
textos y los catálogos los rearma desde la base, así que cambiarlos no tiene efecto.
Después **comprime el contenido de `paquete/`** (que `manifiesto.json` quede en la raíz del ZIP) y súbelo en Captura
con «Subir extracción» en el mismo lote.

**Ids:** todos empiezan con el prefijo del lote, `<lote_id>.` (con punto): afirmaciones `<lote_id>.a001`, cifras
`<lote_id>.c001`, demanda `<lote_id>.d001` y percepción `<lote_id>.p001`. Numera en orden, sin huecos ni repetidos.
Si vuelves a subir el mismo lote corregido, **conserva los ids** de lo que sigue igual: lo que ya no venga se retira.

### `afirmaciones.csv`
| columna | valor |
|---|---|
| `afirmacion_id` | `<lote_id>.a001`, `<lote_id>.a002`… |
| `lote_id` | el id del lote |
| `doc_id` | el del encabezado `=== DOC …` |
| `actor` | clave de un contendiente de `catalogos/actores.csv` (obligatorio) |
| `localizador` | `§n`, `hh:mm:ss` o `titular`, tal como aparece en el texto |
| `forma` | `cita_directa` · `parafrasis` |
| `hablante_confianza` | audio y video: `alta` · `media` · `baja`; prensa: `na` |
| `tema` | clave de `catalogos/temas.csv` |
| `subtema` | texto libre corto |
| `afirmacion` | cita directa: texto literal (al menos 90 % igual al párrafo; puedes recortar con «…»). Paráfrasis: resumen fiel |
| `tipo` | `vision` · `diagnostico` · `propuesta` · `compromiso` · `ataque` · `defensa` · `alianza` · `dato_citado` · `otro` |
| `concrecion` | `idea_general` · `propuesta` · `compromiso_cifra_fecha` |
| `municipios` | nombres separados por `;` (informativo) |
| `municipios_clave` | claves de 5 dígitos de `referencia/municipios.csv` separadas por `;` (son las que cuentan) |
| `actores_mencionados` | claves del catálogo de actores separadas por `;` |
| `blanco` | claves de `catalogos/blancos.csv` separadas por `;`: **obligatorio** en `ataque` y `defensa`; vacío en los demás tipos |
| `datos_citados` | cifras o hechos que usa como argumento |
| `notas` | dudas y contexto |
| `revisado` | prensa: `por_verificar_fuente`; audio y video: `por_verificar_audio` |

### `cifras_citadas.csv` (una fila por cada cifra de una afirmación)
| columna | valor |
|---|---|
| `cifra_id` | `<lote_id>.c001`… |
| `afirmacion_id` | la afirmación que la dice (de `afirmaciones.csv`) |
| `actor_id` | el mismo actor de la afirmación |
| `fecha` | la fecha del documento (AAAA-MM-DD) |
| `indicador` | clave de `referencia/indicadores.csv` si la cifra es ese indicador; si no hay, un nombre corto en minúsculas con `_` |
| `valor` | número sin separadores de miles (`4000`, `12.5`); un rango como `10-15` |
| `unidad` | `%`, `pesos`, `empleos`, `personas`… |
| `periodo_referido` | a qué periodo se refiere («2025», «feb 2026», «sexenio») |
| `fuente_que_cita` | la fuente que menciona el actor, si menciona una |
| `fuente_oficial_comparable` | qué fuente oficial serviría para cotejarla, si la conoces |
| `valor_oficial` | vacío (lo coteja VETA) |
| `estado` | `por_verificar`; `inconsistente_consigo_mismo` si contradice otra cifra del mismo actor en el lote (dilo en `notas`) |
| `notas` | contexto |

### `demanda.csv` y `percepcion.csv`
Las columnas y su criterio son los de la segunda parte. Diferencias: los ids llevan el prefijo del lote
(`<lote_id>.d001`, `<lote_id>.p001`); `municipio` es la clave de 5 dígitos (en percepción, vacío = estatal);
`fragmento` es la cita textual corta que respalda la fila.

---

# Segunda parte · reglas de criterio (versión 3.1 del prototipo)

# Instrucciones de extracción (para el asistente) · versión 3.1

Versión 3.1 (3 dic 2026, tras la prueba ciega con Sonnet): una fila de demanda **por problema distinto** (queja y
petición sobre el mismo problema van juntas: regla de demanda 7) y el valor `partido_propio` en `percepcion.quien`
(regla de percepción 6).
Versión 3 (3 dic 2026): agrega **percepción** (sección «Percepción»: lo que otros dicen de actores, partidos y
gobiernos). Se extrae desde ya para no releer los lotes; entra a VETA con el contrato 1.3.
Versión 2 (2 dic 2026, contrato 1.2): agrega **dolor y demanda por municipio** (sección «Dolor y demanda») y los
**lotes de VETA** (`prensa-AAAA-NNNN`). Lo de la versión 1 sigue igual.

Recibes un lote (`datos/lotes/<lote_id>.txt`). Tu trabajo es convertirlo en **tres archivos**:
1. `afirmaciones`: **una fila por cada cosa que un actor afirma, propone, promete, critica o cita**.
2. `demanda`: **una fila por cada queja, petición o problema concreto que la nota reporta en un municipio**, lo diga
   o no un actor.
3. `percepcion`: **una fila por cada juicio que alguien que no es actor del catálogo expresa sobre un actor, un
   partido o un gobierno** (ciudadanía, organizaciones, columnistas, el propio medio).

Lee cada documento completo. Un mismo párrafo puede dar filas en uno, varios o ninguno de los tres archivos.

## Qué cuenta como afirmación del actor
- Lo que **él** dice, en cita textual o parafraseado por el medio.
- **No** cuenta lo que el periodista, columnista u otros actores dicen **de él**. Excepción: si un columnista
  le atribuye una postura concreta, se registra como `parafrasis` con nota "atribuido por columnista".
- En videos: el entrevistador, el narrador de una nota de TV y el público **no** se registran.

## Columnas de afirmaciones (en este orden, CSV con encabezado, UTF-8)
| columna | valores |
|---|---|
| `doc_id` | el del encabezado `=== DOC ...` |
| `actor` | quién hace la afirmación, clave de `config/actores.csv`. Opcional en lotes de Chema (si falta: `chema`); **obligatoria en `rivales_*` y en los lotes de VETA** |
| `localizador` | `§n` (párrafo), `hh:mm:ss` (bloque de video) o `titular` |
| `forma` | `cita_directa` (está entre comillas en la nota, o la dice él en el video) · `parafrasis` (el medio lo resume) |
| `hablante_confianza` | solo video: `alta` · `media` · `baja`. Prensa: `na` |
| `tema` | uno de `config/temas.csv` |
| `subtema` | texto libre corto (ej. "Fondo Minero", "IMSS-Bienestar") |
| `afirmacion` | si es cita directa: **texto literal** (puedes recortar con "…", no cambiar palabras). Si es paráfrasis: resumen fiel en tercera persona |
| `tipo` | `vision` · `diagnostico` · `propuesta` · `compromiso` · `ataque` · `alianza` · `dato_citado` · `otro` |
| `concrecion` | `idea_general` · `propuesta` (qué hacer) · `compromiso_cifra_fecha` (con cifra, plazo o meta verificable) |
| `municipios` | nombres del catálogo (`config/municipios.csv`) separados por `;` (vacío si no menciona) |
| `actores_mencionados` | personas o instituciones, separados por `;` |
| `datos_citados` | cifras o hechos que usa como argumento (para verificarlos después) |
| `notas` | dudas, contexto, "atribuido por columnista", "boletín replicado en N medios", etc. |

## Reglas
1. **No inventes ni completes.** Si el texto es ambiguo, registra lo que dice y explica la duda en `notas`.
2. Una idea repetida en dos párrafos del mismo documento va **una vez** (el primer localizador).
3. Si el documento dice `copias: N`, anota en `notas` "boletín replicado en N medios".
4. Si el bloque de video mezcla voces, registra solo su parte y baja `hablante_confianza`.
5. Los bloques con ⟨?⟩ tienen transcripción dudosa: si citas de ahí, `hablante_confianza` ≤ `media` y nota "verificar audio".
6. Documento sin afirmaciones ni demanda: no generes filas, pero menciónalo en el resumen final.
7. Al final, un resumen de 5 a 10 líneas: temas dominantes del lote, lo más concreto que propuso cada actor,
   contradicciones o cambios respecto a lotes anteriores (si los conoces), **municipios con más demanda y de qué**, y
   documentos sin filas.

## Lotes de rivales (`rivales_*`)
- Se registra lo que dicen **los rivales** (rol=rival en `config/actores.csv`), uno por fila con su `actor`.
  Lo que dice Chema en esas notas **no** se registra otra vez: ya se extrajo en los lotes de prensa.
- El encabezado de cada documento indica `rivales: actor:nivel`; lee el documento completo de todas formas,
  porque puede hablar otro rival que no aparece como protagonista.
- Mismas reglas y catálogos. Usa `tipo=ataque` cuando el rival critica a otro aspirante y anota a quién en
  `actores_mencionados` (así sale la tabla "ataques a Chema").
- Los dirigentes (Alito, Patricia Gomez, Raúl Castañeda, Sergio Acosta…) **no** son actores: no se registran.

## Lotes de VETA (`prensa-AAAA-NNNN`)
Son las notas que recolecta VETA desde el 10 nov 2026 (búsquedas por actor y, sobre todo, **por municipio y
tema**). El texto se exporta desde VETA con su numeración `§n`; no la cambies.
- **El texto ya viene anonimizado** (ADR-033): las personas del público aparecen sustituidas. Los actores públicos
  conservan su nombre.
- Muchas notas no traen a ningún actor del catálogo: son notas locales (falta de agua, una calle, un hospital).
  **Esas son la fuente principal de la demanda.**
- Registra las afirmaciones de los actores de `datos/lotes/actores_veta.csv` con `tipo = contendiente` que hablen en
  la nota. Los `referente` (la presidenta, el gobernador, etc.) solo cuando hablan de Zacatecas; las demás filas del
  catálogo (partidos, opciones de encuesta) nunca son autores de una afirmación. Un
  alcalde, un funcionario o un diputado que no esté en el catálogo **no** genera afirmación; si reporta o reconoce un
  problema de su municipio, sí puede ser señal de demanda (`formulada_por = autoridad`).
- El encabezado puede marcar `medio_propio`: se registra igual; VETA lo cuenta aparte.

## Dolor y demanda
Una señal es **una queja, petición o problema concreto que la nota sitúa en un municipio de Zacatecas o en todo el
estado**: qué falta, qué falla o qué se pide, y dónde. Es lo que alimenta «Dolor y demanda» y la capa «Lo que se pide» del mapa.

### Columnas de demanda (en este orden, CSV con encabezado, UTF-8)
| columna | valores |
|---|---|
| `doc_id` | el del encabezado `=== DOC ...` |
| `localizador` | `§n` o `titular`: el párrafo donde está la señal |
| `municipio` | **un** nombre del catálogo (`config/municipios.csv`). Si el mismo problema se reporta en tres municipios, son tres filas. **Vacío** = nivel estatal: el problema se plantea para todo Zacatecas («faltan medicamentos en los hospitales del estado») y no para municipios concretos |
| `tema` | uno de `config/temas.csv` (agua, seguridad, salud, servicios_publicos, campo, vivienda, abuso_autoridad, derechos_laborales, proteccion_civil, costo_vida…). Si no cabe en ninguno: `otro`; la señal entra igual al dolor. **No inventes temas** |
| `asunto` | **obligatorio**: de qué se queja la gente, en pocas palabras y con el lenguaje de la queja («agua cada 8 días», «adeudos a trabajadores del ayuntamiento», «daños por explosión sin apoyo»). **Antes de crear uno, busca en `datos/extraccion/asuntos.csv` si ya existe uno que diga lo mismo y reutilízalo tal cual**; si no, crea uno nuevo. Sin nombres de particulares |
| `tipo` | `queja` (reclamo por algo que falla) · `peticion` (algo que se pide a una autoridad) · `problema_reportado` (el medio o una autoridad informa un problema o un hecho que muestra una carencia, aunque nadie lo reclame en la nota) |
| `formulada_por` | `ciudadania` · `organizacion` (colectivos, productores, sindicatos) · `autoridad` · `medio` · `no_se_sabe` |
| `fragmento` | cita **literal** corta del párrafo que prueba la señal (puedes recortar con "…", no cambiar palabras) |
| `notas` | dudas o contexto ("misma queja en otra nota", "localidad: …", "cifra: 300 familias sin agua") |

### Sí es demanda
- «Vecinos de [colonia] llevan tres semanas sin agua» → `queja`, `agua`, `ciudadania`.
- «Productores piden al gobierno que adelante el pago del apoyo al frijol» → `peticion`, `campo`, `organizacion`.
- «El alcalde reconoció que el hospital no tiene especialistas desde octubre» → `problema_reportado`, `salud`,
  `autoridad`.
- «La carretera a [localidad] sigue cerrada por el puente caído» (lo dice el medio) → `problema_reportado`,
  `infraestructura`, `medio`.

- «Enfrentamiento armado en [localidad]; cuatro muertos» (lo reporta el medio, sin reclamo) →
  `problema_reportado`, `seguridad`, `medio`. **Los hechos también son dolor** (decisión del usuario, 3 dic 2026):
  violencia, explosiones, incendios o accidentes que muestran una carencia del municipio entran aunque nadie reclame
  en la nota. `tipo` y `formulada_por` permiten después separar lo que la gente reclama de lo que reporta el medio;
  al capturar no se excluye. **No hace falta que la nota diga cuál es la carencia:** un accidente vial con muertos o
  heridos, un incendio, un atentado o una desaparición son dolor por sí mismos (accidente vial → `seguridad` y
  asunto «accidentes viales» o el que ya exista; en `notas`, el tramo y las cifras).
- Lo que sale de recuadros de enlaces («Te puede interesar», «Lee también») no es parte de la nota: sin fila.
- **Antecedentes:** un hecho anterior que la nota solo recuerda como contexto («se suma al atentado de agosto en
  Ojocaliente», «antes hubo ataques en Tabasco y Luis Moya») no genera fila: ya cuenta en la nota que lo reportó.
  Tampoco una lista de municipios donde algo «se ha buscado» o «se realiza» sin un caso concreto en cada uno. Sí
  genera fila si la nota trae algo nuevo del hecho en ese municipio (daños sin atender, una cifra nueva, un reclamo).

### No es demanda
- Lo que no es un problema: inauguraciones, promoción, logros de gobierno, notas de sociedad.
- La opinión general sin hecho concreto («la inseguridad es grave en el estado»).
- La propuesta o promesa de un actor: va en afirmaciones.
- Lo que pasa fuera de Zacatecas, o lo que es solo nacional (sin decir nada de Zacatecas).
- Un problema estatal **sí se registra**, con `municipio` vacío (decisión del usuario, 3 dic 2026). Si la nota
  nombra municipios concretos, van ellos y no la fila estatal. Las filas estatales se guardan pero todavía no viajan a
  VETA (pendiente del rediseño de «Dolor y demanda»).

### Reglas de demanda
1. **Nunca escribas quién se queja** (R4, R5): ni nombres, ni cargos que identifiquen a un particular («la dueña de
   la tienda de la esquina»). En `fragmento`, un particular va como `[persona]`. Las autoridades y los actores
   públicos sí pueden nombrarse en `notas`.
2. Si en el texto ves un **nombre de un particular que la anonimización dejó pasar**, no lo copies: anota en el
   resumen final `doc_id §n: posible nombre sin anonimizar`, para que el usuario lo marque en VETA antes de importar.
3. La misma señal repetida en el mismo documento va **una vez**. La misma queja en dos notas distintas va en las dos
   (son dos fuentes) y se anota en `notas` «misma queja en <doc_id>».
4. Una cifra del problema (familias, días, kilómetros) va en `notas`, tal como la dice la nota.
5. **El tema no limita la demanda.** Si la queja es real pero no cabe en ningún tema, regístrala con `tema = otro` y
   un buen `asunto`: entra al dolor igual que las demás. Nunca la descartes por
   no tener tema.
6. **Asuntos:** prefiere reutilizar a crear. Dos redacciones distintas de la misma queja («no hay agua», «falta de
   agua en la colonia») deben quedar con el mismo asunto. Un asunto nombra la queja, no el lugar ni la fecha (eso ya
   va en otras columnas).
7. **Una fila por problema distinto, no por párrafo ni por frase.** Si en la misma nota se reclama un problema y
   además se pide algo sobre ese mismo problema (se quejan del retraso en el pago y piden que se les pague), es **una**
   fila: `tipo` el que pese más en la nota (en caso de duda, `queja`) y lo demás en `notas` («también piden …»). Son
   filas distintas los problemas distintos aunque vengan de la misma protesta: si trabajadores eventuales protestan
   porque no tienen seguro social y además piden aumento, base y que se reconozca su sindicato, son **dos** filas (la
   falta de seguro social, y el pliego laboral con sus tres puntos en `notas`). Los detalles de un mismo problema
   (peritajes, retrasos, orientación a los afectados de la misma explosión) van en `notas` de su fila. Pregúntate:
   ¿la autoridad lo resolvería con una sola acción? Si sí, es una fila. Un **hecho** (atentado, amenaza) y sus
   **daños** son problemas distintos.

## Percepción
Una fila es **un juicio (bueno, malo o mixto) sobre un actor, un partido o un gobierno**, dicho por alguien que no es
actor del catálogo: vecinos, organizaciones, columnistas o el propio medio. Es lo que alimenta «Lo que dicen de» y la
escucha social.

### Columnas de percepción (en este orden, CSV con encabezado, UTF-8)
| columna | valores |
|---|---|
| `doc_id` | el del encabezado `=== DOC ...` |
| `localizador` | `§n` o `titular` |
| `municipio` | un nombre del catálogo si el juicio se sitúa en un municipio; vacío si es estatal o general. **Obligatorio** si `sobre = gobierno_municipal` |
| `sobre` | de quién se habla: clave de `datos/lotes/actores_veta.csv` (actores y partidos) o `gobierno_estatal`, `gobierno_federal`, `gobierno_municipal`, `legislativo`. Un funcionario o alcalde que no está en el catálogo va como su gobierno y su nombre en `notas` |
| `tono` | `favorable` · `desfavorable` · `mixto` |
| `quien` | `ciudadania` · `organizacion` · `columnista` · `medio` · `politico` (dirigente, legislador o funcionario que no es actor del catálogo) · `partido_propio` (dirigente, legislador, funcionario o militante **del mismo partido** que el actor o partido del que habla; regla 6) · `no_se_sabe` |
| `tema` | uno de `config/temas.csv`, o `otro` |
| `asunto` | de qué va el juicio, en pocas palabras («no atiende la falta de agua», «alcalde ausente»). Sin nombres de particulares |
| `fragmento` | cita **literal** corta que prueba el juicio (puedes recortar con "…"); un particular va como `[persona]` |
| `notas` | contexto: nombre del columnista o del funcionario aludido, «sin confirmar», «misma opinión en <doc_id>» |

### Sí es percepción
- «Vecinos acusan que el alcalde nunca está en el municipio» → `gobierno_municipal`, `desfavorable`, `ciudadania`.
- Una columna que dice que un aspirante «es el que mejor conoce el campo» → su clave, `favorable`, `columnista`.
- El medio califica al gobierno estatal de «omiso» ante una crisis → `gobierno_estatal`, `desfavorable`, `medio`.

### No es percepción
- Lo que dice un **actor del catálogo** de otro: va en afirmaciones (`tipo = ataque` o `alianza`).
- La noticia neutra («el gobernador inauguró…»): sin juicio no hay fila.
- La queja sobre un servicio sin señalar a nadie: va en demanda. Si la queja **sí** culpa a un gobierno o actor, va
  en los dos archivos.
- Encuestas: tienen su propia tabla.

### Reglas de percepción
1. Igual que en demanda: **nunca escribas quién del público opina**; los columnistas, medios y funcionarios sí se
   nombran en `notas`.
2. Un juicio repetido en el mismo documento va una vez; el mismo juicio en dos notas va en las dos.
3. Si el juicio es una acusación sin pruebas, regístralo igual y anota «sin confirmar»: la percepción mide lo que se
   dice, no si es cierto.
4. Un juicio de alcance nacional sobre un partido o el gobierno federal se registra con `municipio` vacío y la nota
   «nacional», para poder separarlo de lo que se dice en Zacatecas.
5. Las encuestas y los mercados de apuestas no son percepción: menciónalos en el resumen.
6. **Lo que dice el propio partido** (decisión del usuario, 3 dic 2026): el juicio de alguien del mismo partido que el
   aspirante o partido del que habla (el dirigente del PRI sobre Chema, una diputada de Morena sobre Díaz) **sí se
   registra**, con `quien = partido_propio`. VETA lo cuenta aparte, para que no infle el tono, y lo usa para leer la
   unidad o la división interna: una crítica del propio partido vale mucho, así que nunca la omitas.
   - **Solo cuenta el mismo partido**, no los aliados, mientras la coalición no esté registrada (el convenio vence el
     4 ene 2027): un dirigente del PAN que elogia a Chema va como `politico` (es justo la señal de alianza). Cuando la
     coalición exista, sus partidos pasan a contar como propios.
   - Si no se sabe a qué partido pertenece quien opina, `politico` y la duda en `notas`.
7. **Medio propio:** lo que publica un medio marcado `medio_propio` en el encabezado (B15) sobre su aspirante se
   registra igual, con `quien = medio`; VETA lo separa por el documento. Un titular de medio propio que solo nombra al
   aspirante con su cargo deseado («Chema Gobernador») no es un juicio: sin fila.
