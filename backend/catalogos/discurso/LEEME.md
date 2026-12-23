# Semillas del discurso

Catálogos editables de la recolección, la verificación de cifras y las encuestas.

**Datos reales de actores fuera del repositorio (cierre de E8, R9 y ON-05).** `actores.csv`, `busquedas.csv`,
`terminos_wp.csv`, `vinculos_actores.csv`, `registro_legislativo.csv`, `escenarios_encuesta.csv`,
`cifras_indicadores.csv` y los dos vocabularios son aquí **plantillas con actores ficticios**. Las reales viven en
la carpeta privada (`~/veta-privado/semillas/discurso/`, montada en `/privado` y señalada por `VETA_PRIVADO_DIR`).
VETA lee cada archivo de la carpeta privada si existe ahí y, si no, la plantilla (`entorno/adaptadores/semillas.py`).
La carpeta privada entra al respaldo cifrado (tipo `privado`). Las pruebas usan las plantillas; las que comparan
contra el prototipo o el paquete reales leen la carpeta privada y se omiten sin ella.

**`postulaciones_encuesta.csv` (sesión 9 de E8).** Con qué partido o coalición plantea cada encuesta a un candidato
en un escenario (`encuesta,escenario,actor,postulado_por,nota`). Solo se llena con lo que dice la encuesta: sin fila,
el candidato se compara contra su partido. Aquí va solo el encabezado; las filas reales están en la carpeta privada.
`sembrar_verificacion` crea las que faltan (las de una encuesta que no está se informan) y el panel las edita
(«Postulaciones en encuestas»). Las coaliciones (`pan_pri`, `morena_pvem`…) deben existir en el catálogo de actores.

**`sectores.csv` (E9, RF-M3-10).** Sectores a los que se dirige el discurso (`clave,nombre,descripcion`): grupos de
población o de actividad, nunca personas (R4). Son genéricos y viven en el repositorio. `sembrar_recoleccion` crea
los que faltan sin tocar lo editado; el panel los edita y los retira («Sectores…», con «vigente»). En `/captura` son
un campo opcional de catálogo cerrado; lo importado del paquete no trae sector.
