# Respuestas grabadas (E6)

Respuestas reales de las fuentes para probar los revisores sin salir a la red. Las sirve el servidor local de
`tests/servidor_local.py`; las pruebas están en `tests/integracion/test_respuestas_grabadas.py`.

- **Regenerar** (a mano, nunca en las pruebas ni en `verificar.sh`; pide tokens en `~/.config/veta/.env`):
  `docker compose -f compose.yaml -f compose.dev.yaml run --rm --no-deps web python manage.py grabar_respuestas [nombre ...]`
- Cada nombre deja `<nombre>.<ext>` (el cuerpo) y `<nombre>.meta.json` (URL sin secretos, código y encabezados).
- La grabadora usa el mismo cliente que los revisores (HTTPS verificado, `robots.txt`, agente, espera) y no escribe
  nada que lleve el token o nombres de campo de datos personales. `solo_absolutas` en una especificación relaja la
  revisión a CURP, RFC, correo y clave de elector, con una nota de por qué.

Grabadas el 6 nov 2026: Banxico (20 series del cuadro CE166: oportuno e histórico), INEGI (indicador 1002000001,
nacional: reciente e histórico), la CNBV (página de bases de datos y el libro de marzo de 2026), el Monitor de
Sequía (libro completo, con ETag) y el DataStore del SESNSP (metadatos del recurso, una muestra de 3 registros y la
serie completa de Zacatecas: 62,524 registros en dos páginas de 32,000, unos 27 MB, por decisión del usuario).

`robots.txt` solo deja una nota (decisión del usuario, 6 nov): el de datos.gob.mx dice `Disallow: /api/` y el del
SMN responde 500; se consulta igual, respetando su `Crawl-delay`.
