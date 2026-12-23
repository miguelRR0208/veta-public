"""Unidad: los catálogos cerrados del discurso (E2) existen y traen exactamente los valores del diccionario.

Salen de los dominios D-06 a D-20 del diccionario y de los nuevos D-45 a D-52 que agregó la construcción de
E2. Si el diccionario cambia, esta prueba es la que debe cambiar primero.
"""

import csv
from collections import defaultdict

import pytest

from veta.plataforma.adaptadores.orm.semillas import CATALOGOS, RUTA_DOMINIOS

ESPERADOS: dict[str, set[str]] = {
    # D-06
    "dom_estado_verificacion": {"verificado", "por_verificar_audio", "por_verificar_fuente", "contradicho"},
    # D-07
    "dom_tipo_afirmacion": {
        "vision",
        "diagnostico",
        "propuesta",
        "compromiso",
        "ataque",
        "defensa",
        "alianza",
        "dato_citado",
        "otro",
    },
    # D-08
    "dom_concrecion": {"idea_general", "propuesta", "compromiso_cifra_fecha"},
    # D-09
    "dom_forma_afirmacion": {"cita_directa", "parafrasis"},
    # D-10
    "dom_confianza_hablante": {"alta", "media", "baja", "na"},
    # D-11
    "dom_tipo_actor": {"contendiente", "referente", "partido_coalicion", "opcion"},
    # D-12
    "dom_tipo_documento": {
        "prensa",
        "video",
        "legislativo",
        "encuesta",
        "otro",
        "redes",
    },  # redes: contrato 1.3
    # D-13
    "dom_formato_documento": {
        "nota",
        "columna",
        "entrevista",
        "podcast",
        "contenido_propio",
        "registro_oficial",
        "publicacion",  # contrato 1.3: publicación pública de un grupo de redes
    },
    # D-14
    "dom_estado_cifra": {
        "por_verificar",
        "coincide",
        "difiere",
        "sin_fuente_oficial",
        "inconsistente_consigo_mismo",
    },
    # D-15
    "dom_metodo_encuesta": {"vivienda", "telefonica", "app", "en_linea"},
    # D-16
    "dom_metrica_encuesta": {
        "intencion_bruta",
        "intencion_efectiva",
        "intencion_interna",
        "preferencia_partido",
        "rechazo_partido",
        "conocimiento",
        "opinion_buena",
        "opinion_mala",
        "saldo_publicado",
        "aprobacion",
        "desaprobacion",
        "principal_problema",
        "preferencia_alternancia",
        "preferencia_genero_gobernante",
        "disposicion_voto_si",
        "disposicion_voto_no",
        "conformidad_si",
        "conformidad_no",
    },
    # D-17
    "dom_tipo_evento": {
        "gira",
        "mitin",
        "entrevista",
        "reunion",
        "evento_partido",
        "acto_gobierno",
        "acto_legislativo",
    },
    # D-18
    "dom_tipo_trayectoria": {"iniciativa", "punto_acuerdo", "votacion", "cargo", "comision", "candidatura"},
    # D-19
    "dom_tipo_hallazgo": {
        "oportunidad",
        "riesgo",
        "contraste",
        "tema_vacio",
        "tema_exclusivo",
        "tema_disputado",
        "inconsistencia",
        "alerta",
        "cifra_titular",
        # E5: tipos descriptivos de las reglas de datos (decisión del 5 nov)
        "extremo_estatal",
        "cambio_fuerte",
        # E9, sesión 3: tipo descriptivo de la regla «ataque nuevo» (decisión del 11 nov)
        "ataque_nuevo",
        "prioritario_sin_atencion",
        "coincidencia_demanda",
        # 8 dic 2026: cifras que cambian entre periodos y ataques que se intensifican en una semana
        "cambio_de_cifra",
        "ataque_intensificado",
        # 9 dic 2026: reglas de escucha social (R-01, R-02, R-04, R-05 y R-07)
        "dolor_sin_voz",
        "dolor_persistente",
        "dolor_que_crece",
        "discurso_contra_demanda",
        "percepcion_por_emisor",
        "le_disputan_su_tema",
        "vacio_del_actor",
        "casas_no_coinciden",
        "tendencia_misma_casa",
    },
    # D-20
    "dom_estado_revision": {"borrador", "revisado", "descartado"},
    # D-45: antes en línea en oro.encuesta.registrada_ante
    "dom_registrada_ante": {"ieez", "ine", "no", "por_verificar"},
    # D-46: antes en línea en oro.trayectoria.autoria
    "dom_autoria": {"propia", "suscriptor", "adhesion"},
    # D-47: antes en línea en oro.trayectoria.sentido_voto
    "dom_sentido_voto": {"a_favor", "en_contra", "abstencion", "ausente"},
    # D-48: antes en línea en campana.hallazgo_evidencia.tipo_evidencia; suma «encuesta» (hueco 8 del plan)
    "dom_tipo_evidencia": {
        "afirmacion",
        "encuesta",
        "encuesta_resultado",
        "cifra_citada",
        "evento",
        "trayectoria",
        "propuesta",
        "indicador_valor",
        "resultado_electoral",
        # E11, sesión 3 (decisión 18): señal de oro.demanda_ciudadana, evidencia de «coincidencia_demanda»
        "demanda_ciudadana",
        # 9 dic 2026: lo que se dice de un actor (oro.percepcion), evidencia de hallazgos del paquete
        "percepcion",
    },
    # D-49: antes en línea en oro.blanco.tipo
    "dom_tipo_blanco": {"actor", "partido", "gobierno", "legislativo", "otro"},
    # D-50: antes en línea en oro.medio.metodo
    "dom_metodo_medio": {"wp_api", "web", "google_news", "manual"},
    # D-51: origen de un registro importado o capturado (afirmación, hallazgo)
    "dom_origen_registro": {"regla", "persona", "importado"},
    # D-52: cómo se relaciona un actor con otro (partidos, coaliciones y quien postula a un contendiente)
    "dom_tipo_vinculo": {"militante_de", "postulado_por", "integra"},
}


def _claves_del_csv() -> dict[str, set[str]]:
    claves: dict[str, set[str]] = defaultdict(set)
    with RUTA_DOMINIOS.open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            claves[fila["catalogo"]].add(fila["clave"])
    return claves


def test_son_los_veintitres_catalogos_del_discurso() -> None:
    assert len(ESPERADOS) == 23


@pytest.mark.parametrize("catalogo", sorted(ESPERADOS))
def test_el_csv_trae_exactamente_los_valores_del_diccionario(catalogo: str) -> None:
    assert _claves_del_csv()[catalogo] == ESPERADOS[catalogo]


@pytest.mark.parametrize("catalogo", sorted(ESPERADOS))
def test_cada_catalogo_tiene_su_tabla_en_oro(catalogo: str) -> None:
    assert catalogo in CATALOGOS
    assert CATALOGOS[catalogo]._meta.db_table == f'oro"."{catalogo}'


def test_el_tipo_de_actor_es_el_del_contrato() -> None:
    """D-11 es el catálogo de cuatro tipos del contrato 1.1; el dominio de actores usa la misma lista."""
    from veta.plataforma.dominio.actor import TIPOS_ACTOR

    assert set(TIPOS_ACTOR) == ESPERADOS["dom_tipo_actor"]
