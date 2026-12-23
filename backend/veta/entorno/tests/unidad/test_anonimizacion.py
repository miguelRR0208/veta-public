"""Anonimización al ingresar (ADR-033): ningún texto que llega a plata conserva el nombre de una persona del
público; los actores públicos conservan el suyo (criterio de E10, con textos sintéticos)."""

import csv
from pathlib import Path

import pytest

from veta.entorno.dominio import semillas
from veta.entorno.dominio.anonimizacion import (
    MARCA,
    DiccionarioPublico,
    ReglasAnonimizacion,
    ReglasInvalidas,
    anonimizar,
    leer_reglas,
)
from veta.entorno.dominio.texto import patron_de_actor

SEMILLAS = Path(__file__).resolve().parents[4] / "catalogos" / "discurso"


def _csv(nombre: str) -> list[dict[str, str]]:
    with (SEMILLAS / nombre).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def reglas() -> ReglasAnonimizacion:
    return leer_reglas(_csv("anonimizacion.csv"))


@pytest.fixture(scope="module")
def diccionario() -> DiccionarioPublico:
    actores = semillas.actores(_csv("actores.csv"))
    vocabulario = semillas.vocabulario((SEMILLAS / "vocabulario_publico.txt").read_text(encoding="utf-8"))
    return DiccionarioPublico.crear([patron_de_actor(a.patrones) for a in actores], vocabulario)


# (plantilla, persona del público sembrada). Los nombres son inventados.
CASOS = [
    ("Una mujer, quien se identificó como {}, pidió agua para su colonia.", "Rosalba Quiñones Treviño"),
    ("La vecina {} denunció que no hay alumbrado.", "Marisol Echeverría"),
    ("{}, vecino de la colonia Centro, dijo que el bache sigue ahí.", "Ernesto Valdivia Toledo"),
    ("{}, de 63 años, esperó tres horas en la clínica.", "Herminia Saucedo"),
    ("Doña {} vende tortillas desde hace veinte años.", "Eulalia"),
    ("El productor {} explicó que perdió la cosecha.", "Isidro Montañez de la Cruz"),
    ("Según {}, habitante de Pinos, el agua llega cada tercer día.", "Facundo Arellano"),
    ("Un hombre de nombre {} reclamó por la inseguridad.", "Teodoro Ibarguen"),
    ("Un joven llamado {} quedó herido en el choque.", "Anselmo Briones"),
]


@pytest.mark.parametrize(
    "texto",
    [
        "Reconoció la consolidación del llamado Segundo Piso de la Cuarta Transformación.",
        "Encabeza el llamado Movimiento del Sombrero en Uruapan.",
        "El llamado Plan Hídrico no ha llegado a la colonia.",
    ],
)
def test_el_llamado_de_una_cosa_no_es_una_persona(
    texto: str, reglas: ReglasAnonimizacion, diccionario: DiccionarioPublico
) -> None:
    """DT-53: «el llamado X» nombra un programa o un movimiento, no a alguien del público."""
    r = anonimizar(texto, diccionario, reglas)
    assert r.texto == texto and r.reemplazos == 0


def test_las_personas_del_publico_no_quedan_en_el_texto(
    reglas: ReglasAnonimizacion, diccionario: DiccionarioPublico
) -> None:
    for plantilla, nombre in CASOS:
        r = anonimizar(plantilla.format(nombre), diccionario, reglas)
        for parte in nombre.split():
            if parte[0].isupper():
                assert parte not in r.texto, (plantilla, r.texto)
        assert MARCA in r.texto and r.reemplazos == 1


def test_el_resto_del_texto_no_cambia(reglas: ReglasAnonimizacion, diccionario: DiccionarioPublico) -> None:
    plantilla, nombre = CASOS[2]
    r = anonimizar(plantilla.format(nombre), diccionario, reglas)
    assert r.texto == plantilla.format(MARCA)


def test_los_actores_publicos_conservan_su_nombre(
    reglas: ReglasAnonimizacion, diccionario: DiccionarioPublico
) -> None:
    for frase in [
        "La señora Marisa Ortega recorrió Fresnillo.",
        "Lalo Arriaga, vecino de Fresnillo, presentó su propuesta.",
        "Don Rodrigo Villegas respondió a las críticas.",
    ]:
        r = anonimizar(frase, diccionario, reglas)
        assert r.texto == frase and r.reemplazos == 0


def test_un_texto_con_varias_personas_y_un_actor(
    reglas: ReglasAnonimizacion, diccionario: DiccionarioPublico
) -> None:
    nombres = [n for _, n in CASOS[:3]]
    texto = " ".join(p.format(n) for p, n in CASOS[:3]) + " Lalo Arriaga escuchó a los vecinos."
    r = anonimizar(texto, diccionario, reglas)
    assert r.reemplazos == len(nombres)
    assert "Lalo Arriaga" in r.texto
    assert all(n not in r.texto for n in nombres)


def test_el_detector_marca_nombres_sin_contexto_por_posicion_y_sin_guardarlos(
    reglas: ReglasAnonimizacion, diccionario: DiccionarioPublico
) -> None:
    nombre = "Leocadio Ferrusca"
    texto = f"En la reunión habló {nombre} sobre el agua. La Guardia Nacional vigila la zona."
    r = anonimizar(texto, diccionario, reglas)
    assert r.texto == texto  # sin contexto no se reemplaza: el operador confirma
    assert [r.texto[i:j] for i, j in r.por_revisar] == [nombre]


def test_una_expresion_mal_escrita_no_se_acepta() -> None:
    with pytest.raises(ReglasInvalidas):
        leer_reglas([{"tipo": "disparador", "expresion": "(sin cerrar"}])
    with pytest.raises(ReglasInvalidas):
        leer_reglas([{"tipo": "otro", "expresion": "x"}])
