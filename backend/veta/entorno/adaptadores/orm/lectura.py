"""Refresco de las vistas de lectura de entorno (ADR-014): `lectura.discurso_conteo` y
`lectura.demanda_municipio` (E10).

Se refrescan en concurrente cuando termina una importación o se captura (o quita) una afirmación o una
señal (las lecturas siguen mientras tanto; para eso la
vista tiene un índice único). El rol de la aplicación puede hacerlo gracias al permiso MAINTAIN.
"""

from collections.abc import Iterable

from django.db import connection

# E10, sesión 2: `lectura.demanda_municipio` (señales de demanda ciudadana por municipio, tema y documento).
# E8: `lectura.serie_encuesta` (series de encuestas por escenario, con el saldo calculado).
# E9: `lectura.discurso_semana` y `lectura.discurso_semana_municipio` (conteos por semana: alertas, narrativas
# y reporte semanal); se refrescan con cada importación, captura o retiro, para estar siempre al día.
VISTAS = (
    "lectura.discurso_conteo",
    "lectura.demanda_municipio",
    "lectura.serie_encuesta",
    "lectura.discurso_semana",
    "lectura.discurso_semana_municipio",
    # Contrato 1.3: una fila por señal y por percepción vigentes (pantalla «Dolor y demanda» por asunto).
    "lectura.demanda_senal",
    "lectura.percepcion",
)


def refrescar_lectura(vistas: Iterable[str] = VISTAS) -> None:
    with connection.cursor() as cursor:
        for vista in vistas:
            if vista not in VISTAS:
                raise ValueError(f"«{vista}» no es una vista de lectura de entorno")
            cursor.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {vista}")
