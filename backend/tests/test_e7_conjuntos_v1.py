"""Unidad: las semillas del commit 1 de E7 son coherentes entre sí (conjuntos V1, revisión y «sin dato»).

- `conjuntos.csv` trae los 12 conjuntos de E0-E6 más los 16 nuevos del corte MVP confirmado.
- Cada conjunto apunta a una fuente que existe y usa mecanismo, ritmo, formato y nivel de los dominios
  cerrados; sus campos permitidos no incluyen columnas personales absolutas (R1, R4, RT-13).
- Cada entrada de `revision_conjuntos.json` tiene su conjunto; la del DENUE queda en pausa por falta de
  `condicion` (no se adivina) y la del SESNSP trae la ruptura 2026-01-01.
- `sin_dato_municipal.csv` cubre los indicadores V1 fuera del corte, con motivo, y ninguno de ellos es
  un indicador municipal del corte confirmado.
"""

import csv
import json
from pathlib import Path
from urllib.parse import urlsplit

from veta.ingesta.dominio.configuracion import validar_configuracion
from veta.ingesta.dominio.filtro import validar_campos_permitidos
from veta.territorial.adaptadores.orm.semillas_sin_dato import leer as leer_sin_dato

CATALOGOS = Path(__file__).resolve().parents[1] / "catalogos"
CONJUNTOS_PREVIOS = 12

# (fuente, nombre) de los 16 conjuntos nuevos del commit 1, en el orden del CSV.
CONJUNTOS_NUEVOS = (
    ("F-01", "Directorio Estadístico Nacional de Unidades Económicas (DENUE), Zacatecas"),
    ("F-01", "Censos Económicos 2024, tabulados por municipio (SAIC)"),
    ("F-01", "Producto Interno Bruto por Entidad Federativa (PIBE), Zacatecas"),
    (
        "F-01",
        "Encuesta Nacional de Victimización y Percepción sobre Seguridad Pública (ENVIPE) 2026, Zacatecas",
    ),
    ("F-02", "Índice de Intensidad Migratoria México-Estados Unidos 2020"),
    ("F-11", "Estructura de la propiedad social por municipio (RAN)"),
    ("F-11", "Polígonos de núcleos agrarios, Zacatecas"),
    ("F-01", "Censo Agropecuario 2022, tabulados por municipio"),
    ("F-10", "Apoyos de SADER por municipio, programa y producto (solo agregados)"),
    ("F-10", "Mapa de impacto de la sequía agrícola (SADER)"),
    ("F-12", "Disponibilidad media anual de agua por acuífero (DOF)"),
    ("F-13", "Brechas digitales (BIT), cobertura por localidad"),
    ("F-13", "Mapas de cobertura del servicio móvil (CRT)"),
    ("F-13", "Servicio fijo de acceso a internet, accesos por municipio (BIT)"),
    ("F-15", "Red federal pavimentada (SICT)"),
    (
        "F-01",
        "Encuesta Nacional sobre Disponibilidad y Uso de Tecnologías de la Información en los"
        " Hogares (ENDUTIH) 2025, Zacatecas",
    ),
)

# Indicadores municipales del corte MVP confirmado el 2026-11-08 (los de contexto estatal van aparte).
MUNICIPAL_V1 = {
    "I-040",
    "I-041",
    "I-047",
    "I-050",
    "I-051",
    "I-052",
    "I-053",
    "I-057",
    "I-010",
    "I-011",
    "I-015",
    "I-016",
    "I-024",
    "I-060",
    "I-061",
    "I-063",
    "I-070",
    "I-071",
    "I-072",
    "I-074",
    "I-075",
    "I-076",
    "I-090",
    "I-091",
    "I-092",
    "I-097",
    "I-096",
    "I-094",
    "I-130",
    "I-131",
    "I-132",
    "I-133",
    "I-134",
    "I-135",
}


def _filas(nombre: str) -> list[dict[str, str]]:
    with (CATALOGOS / nombre).open(encoding="utf-8", newline="") as archivo:
        return [{k: (v or "").strip() for k, v in fila.items()} for fila in csv.DictReader(archivo)]


def _dominio(nombre: str) -> set[str]:
    return {f["clave"] for f in _filas("dominios.csv") if f["catalogo"] == nombre}


def test_conjuntos_nuevos_del_corte_y_coherencia_con_dominios() -> None:
    conjuntos = _filas("conjuntos.csv")
    # E10 suma bajo F-40 los conjuntos de las corridas propias de VETA (todo F-40 menos el paquete).
    propios_e10 = [
        c for c in conjuntos if c["fuente"] == "F-40" and c["nombre"] != "Contrato de discurso 1.1"
    ]
    # E8 suma el cuadro I.1 del IMSS (empleo formal estatal, I-099).
    imss_e8 = [
        c for c in conjuntos if c["fuente"] == "F-03" and c["nombre"].startswith("Memoria Estadística")
    ]
    # E13 (sesión 4) suma las cuatro fuentes estatales de «Mi estado» y los extractos de CLUES y de la SEP.
    nombres_e13 = (
        "Estadística de Finanzas Públicas",
        "Encuesta Nacional de Victimización de Empresas",
        "Pobreza multidimensional",
        "Incidencia delictiva estatal",
        "Catálogo CLUES",
        "Catálogo de centros de trabajo",
        "ENCIG, tabulados",
        "ENVIPE, tabulados",
        "ENOE, indicadores",
    )
    estado_e13 = [c for c in conjuntos if c["nombre"].startswith(nombres_e13)]
    assert len(estado_e13) == 10
    # Lo que suma `develop` (integrado el 16 nov): el cierre de la producción agrícola (SIAP, F-10).
    de_develop = [c for c in conjuntos if c["nombre"].startswith("Cierre de la producción agrícola")]
    assert len(de_develop) == 1
    assert len(conjuntos) == (
        CONJUNTOS_PREVIOS
        + len(CONJUNTOS_NUEVOS)
        + len(propios_e10)
        + len(imss_e8)
        + len(estado_e13)
        + len(de_develop)
    )
    claves = {(c["fuente"], c["nombre"]) for c in conjuntos}
    assert len(claves) == len(conjuntos)
    for fuente, nombre in CONJUNTOS_NUEVOS:
        assert (fuente, nombre) in claves, nombre
    fuentes = {f["clave"] for f in _filas("fuentes.csv")}
    for conjunto in conjuntos:
        assert conjunto["fuente"] in fuentes, conjunto["nombre"]
        assert conjunto["mecanismo"] in _dominio("dom_mecanismo"), conjunto["nombre"]
        assert conjunto["ritmo"] in _dominio("dom_ritmo"), conjunto["nombre"]
        assert conjunto["formato"] in _dominio("dom_formato_archivo"), conjunto["nombre"]
        assert conjunto["nivel_territorial"] in _dominio("dom_nivel_territorial"), conjunto["nombre"]
        # R1: ninguna URL de acceso apunta a un dominio bloqueado (el IEEZ se menciona en las
        # filas viejas solo como nota de que rechaza descargas, no como URL a pedir).
        if conjunto["punto_acceso"].startswith("http"):
            assert "ieez.org.mx" not in urlsplit(conjunto["punto_acceso"]).netloc, conjunto["nombre"]
        validar_campos_permitidos(
            tuple(p.strip() for p in conjunto["campos_permitidos"].split(";") if p.strip())
        )
    # Los conjuntos nuevos entran permitidos; no lo está el de la CNBV. El del IMSS sí desde el 15 nov 2026:
    # el operador verificó la licencia de F-03 (uso libre no comercial; fuente removible).
    assert [c["nombre"] for c in conjuntos if c["permitido"] == "false"] == [
        "Base de Datos de Inclusión Financiera (trimestral, por municipio)",
    ]


def test_revision_de_conjuntos_sin_huerfanos() -> None:
    conjuntos = {(c["fuente"], c["nombre"]): c for c in _filas("conjuntos.csv")}
    revision = json.loads((CATALOGOS / "revision_conjuntos.json").read_text(encoding="utf-8"))
    for entrada in revision:
        llave = (entrada["fuente"], entrada["nombre"])
        assert llave in conjuntos, llave
        conjunto = conjuntos[llave]
        campos = tuple(p.strip() for p in conjunto["campos_permitidos"].split(";") if p.strip())
        errores = validar_configuracion(
            conjunto["mecanismo"],
            entrada.get("configuracion", {}),
            campos_permitidos=campos,
            secreto_token=entrada.get("secreto_token"),
        )
        if "Servicio fijo de acceso" in conjunto["nombre"]:
            # Sin `patron_enlace` el conjunto queda en pausa: la semilla no lo adivina.
            assert any("patron_enlace" in e for e in errores)
        else:
            # El DENUE ya no va en pausa: Cuantificar no lleva `condicion` (Sesión 3) y su
            # configuración (las 58 áreas, actividad y estrato) valida completa.
            assert errores == [], (llave, errores)
    sesnsp = next(e for e in revision if "Incidencia delictiva municipal" in e["nombre"])
    assert sesnsp["rupturas"] == ["2026-01-01"]


def test_sin_dato_cubre_los_fuera_del_corte_con_motivo() -> None:
    filas = leer_sin_dato()
    assert len(filas) == len({f["indicador"] for f in filas})
    sin_dato = {f["indicador"] for f in filas if f["presentacion"] == "sin_dato"}
    estatal = {f["indicador"] for f in filas if f["presentacion"] == "estatal"}
    assert estatal == {"I-018", "I-019"}  # solo existen a nivel estatal (Q10)
    assert not (sin_dato & MUNICIPAL_V1)  # ningún municipal del corte queda como sin dato
    assert {"I-012", "I-013", "I-014", "I-017", "I-080", "I-081"} <= sin_dato
