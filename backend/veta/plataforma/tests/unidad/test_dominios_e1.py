"""Unidad: los catálogos cerrados que necesita E1 existen y traen exactamente los valores del diccionario.

Los valores salen del diccionario de datos (dominios D-01 a D-05, D-21, D-28 a D-30 y los nuevos D-38 a
D-44). Si el diccionario cambia, esta prueba es la que debe cambiar primero.
"""

import csv
from collections import defaultdict

import pytest

from veta.plataforma.adaptadores.orm.semillas import CATALOGOS, RUTA_DOMINIOS

ESPERADOS: dict[str, set[str]] = {
    # D-01
    "dom_mecanismo": {"M-01", "M-02", "M-03", "M-04", "M-05", "M-06", "M-07", "M-08"},
    # D-02
    "dom_ritmo": {
        "semanal",
        "quincenal",
        "mensual",
        "trimestral",
        "semestral",
        "anual",
        "quinquenal",
        "decenal",
        "por_eleccion",
        "por_evento",
    },
    # D-03
    "dom_estado_version": {
        "recibida",
        "rechazada_filtro",
        "procesada",
        "cuarentena",
        "retirada",
    },  # E6: retirada
    # D-04
    "dom_regla_validacion": {
        "cambio_formato",  # E6: cambio de columnas contra la versión anterior
        "valor_ilegible",
        "columna_faltante",
        "clave_inexistente",
        "territorio_faltante_o_duplicado",
        "valor_imposible",
        "suma_fuera_tolerancia",
        "ficha_faltante",
        "padron_o_campo_personal",
        "cambio_brusco",
        "ruptura_metodologica",
        "precision_baja",
        "fuente_retrasada",
        "localizador_inexistente",
        "cita_no_coincide",
        "valor_fuera_catalogo",
        "persona_publico",
        "conjunto_no_permitido",
        "formato_no_admitido",
        "proyeccion_inesperada",
        "dato_reservado",
        # E3, commit 4: casilla repetida en los cómputos del IEEZ
        "registro_duplicado",
        # E3, commit 6: avisos de la consolidación electoral en oro
        "seccion_fuera_del_marco",
        "columna_copiada",
        "columna_reservada_con_votos",
        "municipio_no_coincide",
        "casilla_anulada",
        # E13, sesión 4: la fuente publica la cifra como preliminar (EFIPEM, PIBE)
        "preliminar",
        # 8 dic 2026: la cifra citada no aparece en ningún párrafo de su documento
        "cifra_no_aparece",
    },
    # D-05
    "dom_accion_validacion": {"detener", "marcar", "avisar"},
    "dom_alcance_validacion": {"valor", "registro", "archivo"},
    # D-21
    "dom_confianza": {"alta", "media", "baja"},
    # D-28
    "dom_nivel_territorial": {"entidad", "municipio", "localidad", "seccion"},
    # D-29
    "dom_sentido_indicador": {"mas_es_mejor", "mas_es_peor", "neutro"},
    # D-30
    "dom_origen_valor": {"publicado", "calculado"},
    # D-38
    "dom_tipo_marca": {
        "precision_baja",
        "cambio_brusco",
        "suma_fuera_tolerancia",
        "ruptura_metodologica",
        "dato_viejo",
        "cuestionado",
        "censo_completo",
        "reservado",
        # E3, sesión 3: casillas distintas con el mismo identificador en la fuente
        "identificador_repetido",
        # E6, sesión 4: fila de la cuarentena corregida a mano (UI-11)
        "corregido_a_mano",
        # E13, sesión 4: cifra que la fuente publica como preliminar (EFIPEM, PIBE)
        "preliminar",
    },
    # D-39
    "dom_unidad_indicador": {
        "porcentaje",
        "personas",
        "pesos",
        "tasa_100mil",
        "conteo",
        "hectareas",
        "promedio",
        "anios",
        "otro",
    },
    # D-40
    "dom_formato_archivo": {"csv", "xlsx", "json", "gpkg", "shp", "kml", "pdf", "zip"},
    # D-41
    # Internacional y civil: PNUD, ACS, EITI y organizaciones civiles. Propio (E2): análisis de VETA.
    "dom_nivel_fuente": {"federal", "estatal", "municipal", "internacional", "civil", "privado", "propio"},
    # D-42
    "dom_estado_carga": {"en_curso", "completa", "parcial", "detenida"},
    # D-43
    "dom_estado_cuarentena": {"pendiente", "corregido", "descartado"},
    # D-44
    "dom_ambito_localidad": {"urbana", "rural"},
}


def _claves_del_csv() -> dict[str, set[str]]:
    claves: dict[str, set[str]] = defaultdict(set)
    with RUTA_DOMINIOS.open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            claves[fila["catalogo"]].add(fila["clave"])
    return claves


@pytest.mark.parametrize("catalogo", sorted(ESPERADOS))
def test_el_csv_trae_exactamente_los_valores_del_diccionario(catalogo: str) -> None:
    assert _claves_del_csv()[catalogo] == ESPERADOS[catalogo]


@pytest.mark.parametrize("catalogo", sorted(ESPERADOS))
def test_cada_catalogo_tiene_su_tabla_en_oro(catalogo: str) -> None:
    assert catalogo in CATALOGOS
    assert CATALOGOS[catalogo]._meta.db_table == f'oro"."{catalogo}'


def test_los_nombres_visibles_no_estan_vacios() -> None:
    with RUTA_DOMINIOS.open(encoding="utf-8-sig", newline="") as archivo:
        vacios = [f"{f['catalogo']}.{f['clave']}" for f in csv.DictReader(archivo) if not f["nombre"].strip()]
    assert vacios == []
