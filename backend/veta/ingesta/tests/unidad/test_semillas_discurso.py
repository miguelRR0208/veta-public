"""Unidad: la fuente y el conjunto del paquete de discurso (contrato de datos 1.1) en las semillas.

La lista de columnas permitidas se declara aquí tabla por tabla, tal como las define el contrato: si el
contrato cambia, esta prueba es la que debe cambiar primero. Son solo nombres de columnas, ningún
contenido (R9).
"""

import pytest

from veta.ingesta.adaptadores.orm.semillas import leer_conjuntos, leer_fuentes
from veta.ingesta.dominio.filtro import Sensibilidad, clasificar_columna, filtrar

FUENTE = "F-40"
CONJUNTO = "Contrato de discurso 1.1"

# Las 9 tablas del contrato 1.1 (tablas/) y los catálogos que viajan con el paquete (catalogos/)
COLUMNAS_DEL_CONTRATO: dict[str, tuple[str, ...]] = {
    "documentos": (
        "doc_id",
        "tipo",
        "medio",
        "medio_propio",
        "formato",
        "fecha",
        "titulo",
        "url",
        "actor_principal",
        "notas",
    ),
    "afirmaciones": (
        "afirmacion_id",
        "lote_id",
        "doc_id",
        "actor",
        "localizador",
        "forma",
        "hablante_confianza",
        "tema",
        "subtema",
        "afirmacion",
        "tipo",
        "concrecion",
        "municipios",
        "municipios_clave",
        "actores_mencionados",
        "blanco",
        "datos_citados",
        "notas",
        "revisado",
    ),
    "propuestas": (
        "propuesta_id",
        "actor_id",
        "tema",
        "ambito",
        "descripcion_corta",
        "concrecion",
        "primera_mencion",
        "ultima_mencion",
        "num_menciones",
        "afirmaciones",
        "municipios_clave",
        "notas",
    ),
    "cifras_citadas": (
        "cifra_id",
        "afirmacion_id",
        "actor_id",
        "fecha",
        "indicador",
        "valor",
        "unidad",
        "periodo_referido",
        "fuente_que_cita",
        "fuente_oficial_comparable",
        "valor_oficial",
        "estado",
        "notas",
    ),
    "encuestas": (
        "encuesta_id",
        "casa",
        "cliente",
        "levantamiento_inicio",
        "levantamiento_fin",
        "muestra",
        "metodo",
        "margen_error",
        "registrada_ieez",
        "metodologia_publica",
        "fuente_primaria_url",
        "fuente_medio_url",
        "notas",
    ),
    "encuestas_resultados": (
        "resultado_id",
        "encuesta_id",
        "escenario",
        "actor_o_partido",
        "metrica",
        "valor",
        "nota",
    ),
    "eventos": (
        "evento_id",
        "actor_id",
        "fecha",
        "fecha_es_publicacion",
        "municipio_clave",
        "localidad",
        "tipo",
        "con_quien",
        "doc_id",
        "notas",
    ),
    "trayectoria": (
        "registro_id",
        "actor_id",
        "fecha",
        "tipo",
        "descripcion",
        "autoria",
        "resultado",
        "fuente_oficial_url",
        "notas",
        "fecha_precision",  # contrato 1.4
        "tema_fuente",  # contrato 1.4
    ),
    "hallazgos": (
        "hallazgo_id",
        "fecha",
        "oracion",
        "tipo",
        "actores",
        "temas",
        "municipios_clave",
        "evidencia",
        "confianza",
        "caducidad",
        "estado_revision",
        "notas",
    ),
    # contrato 1.2 (2 dic 2026): dolor y demanda por municipio
    "demanda": (
        "senal_id",
        "doc_id",
        "localizador",
        "municipio",
        "tema",
        "asunto",
        "tipo",
        "formulada_por",
        "fragmento",
        "notas",
    ),
    # contrato 1.3 (3 dic 2026): lo que se dice de actores y gobiernos (municipio vacío = estatal)
    "percepcion": (
        "percepcion_id",
        "lote_id",
        "doc_id",
        "localizador",
        "municipio",
        "sobre",
        "tono",
        "quien",
        "tema",
        "asunto",
        "fragmento",
        "notas",
    ),
    # catálogos
    "actores": ("actor", "nombre", "rol", "partido", "patrones", "tipo"),
    "opciones_encuesta": ("clave", "nombre", "tipo"),
    "temas": ("tema", "descripcion"),
    "temas_ambitos": ("tema", "ambito_num", "ambito"),
    "blancos": ("blanco", "tipo", "descripcion"),
    "medios": ("medio", "dominio", "medio_propio", "metodo", "notas"),
}


def _conjunto():  # type: ignore[no-untyped-def]
    (c,) = [c for c in leer_conjuntos() if (c.fuente, c.nombre) == (FUENTE, CONJUNTO)]
    return c


def test_la_fuente_propia_existe_con_licencia_de_uso_interno() -> None:
    (f,) = [f for f in leer_fuentes() if f.clave == FUENTE]
    assert f.nivel == "propio"
    assert f.removible is False
    assert f.licencia.strip() and f.licencia != "por_verificar"


def test_el_conjunto_entra_por_m08_como_zip_y_esta_permitido() -> None:
    c = _conjunto()
    assert (c.mecanismo, c.formato, c.permitido, c.requiere_token) == ("M-08", "zip", True, False)
    assert c.ritmo == "semanal"  # la recolección es semanal por defecto


@pytest.mark.parametrize("tabla", sorted(COLUMNAS_DEL_CONTRATO))
def test_cada_columna_del_contrato_esta_permitida(tabla: str) -> None:
    permitidas = set(_conjunto().campos_permitidos)
    assert set(COLUMNAS_DEL_CONTRATO[tabla]) <= permitidas, tabla


def test_la_lista_no_trae_nada_que_el_contrato_no_use() -> None:
    usadas = {c for columnas in COLUMNAS_DEL_CONTRATO.values() for c in columnas}
    assert set(_conjunto().campos_permitidos) == usadas


def test_ninguna_columna_permitida_es_un_dato_personal_absoluto() -> None:
    assert all(clasificar_columna(c) is not Sensibilidad.ABSOLUTA for c in _conjunto().campos_permitidos)


def test_solo_nombre_es_un_posible_dato_personal_y_se_permite_a_proposito() -> None:
    """`nombre` está en los catálogos de actores y de opciones (personas públicas y partidos)."""
    posibles = [c for c in _conjunto().campos_permitidos if clasificar_columna(c) is Sensibilidad.POSIBLE]
    assert posibles == ["nombre"]


@pytest.mark.parametrize("tabla", sorted(COLUMNAS_DEL_CONTRATO))
def test_el_filtro_acepta_cada_tabla_del_contrato_completa(tabla: str) -> None:
    r = filtrar(COLUMNAS_DEL_CONTRATO[tabla], permitido=True, campos_permitidos=_conjunto().campos_permitidos)
    assert r.aceptado and r.descartadas == ()


def test_una_columna_extra_de_telefono_se_descarta_sin_leerse() -> None:
    columnas = (*COLUMNAS_DEL_CONTRATO["documentos"], "telefono")
    r = filtrar(columnas, permitido=True, campos_permitidos=_conjunto().campos_permitidos)
    assert r.aceptado and r.descartadas == ("telefono",)


def test_una_columna_de_curp_rechaza_el_archivo() -> None:
    columnas = (*COLUMNAS_DEL_CONTRATO["documentos"], "curp")
    assert not filtrar(columnas, permitido=True, campos_permitidos=_conjunto().campos_permitidos).aceptado
