"""Integración: los cómputos por casilla del IEEZ pasan a oro con el ORM (E3, commit 6).

Municipios, marco provisional y actas sintéticos con la forma de los reales; la lectura de plata se
sustituye por un falso. La carga de esta consolidación y sus avisos quedan en la plata de ingesta.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction

from veta.ingesta.aplicacion.consultas import ActaLeida, LinajeVersion, ListaNominalLeida, SeccionLeida
from veta.territorial.adaptadores.orm.electoral import (
    Candidatura,
    Casilla,
    Eleccion,
    ListaNominalSeccion,
    MarcoElectoral,
    OpcionBoleta,
    Partido,
    ResultadoCasilla,
    Seccion,
    SeccionCorrespondencia,
)
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.lectura_electoral import ResultadoTerritorio
from veta.territorial.adaptadores.orm.repositorio import RepositorioTerritorioOrm
from veta.territorial.adaptadores.orm.repositorio_electoral import (
    RepositorioElectoralOrm,
    RepositorioMarcoOrm,
)
from veta.territorial.adaptadores.orm.territorio import EquivalenciaClave
from veta.territorial.aplicacion.actualizar_resultados import actualizar_resultados
from veta.territorial.aplicacion.consolidar_electoral import ACUERDO_2021, REGLA_ORO, consolidar_computos
from veta.territorial.aplicacion.consolidar_lista_nominal import consolidar_lista_nominal
from veta.territorial.aplicacion.consolidar_marco import ACUERDO_PROVISIONAL, consolidar_marco_electoral

pytestmark = pytest.mark.django_db(transaction=True)

Version = apps.get_model("ingesta", "Version")
Carga = apps.get_model("ingesta", "Carga")
Validacion = apps.get_model("ingesta", "Validacion")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")


def _cuadro(x: float, lado: float = 1_000) -> bytes:
    p = Polygon(((x, 1e6), (x + lado, 1e6), (x + lado, 1e6 + lado), (x, 1e6 + lado), (x, 1e6)))
    return bytes(MultiPolygon(p, srid=6372).wkb)


def _version(conjunto: str, letra: str) -> int:
    version = Version.objects.create(
        conjunto=apps.get_model("ingesta", "Conjunto").objects.get(nombre__startswith=conjunto),
        sha256=letra * 64,
        ruta=f"{letra}{letra}/{letra}.bin",
        nombre_original=f"{letra}.bin",
        bytes=1,
        fecha_obtencion=datetime(2026, 11, 4, tzinfo=UTC),
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="procesada",
        ficha={},
    )
    return int(version.pk)


class LectorSecciones:
    def __init__(self, version_id: int) -> None:
        self.version_id = version_id

    def es_secciones_ine(self, version_id: int) -> bool:
        return version_id == self.version_id

    def secciones_ine(self, version_id: int) -> list[SeccionLeida]:
        return [
            SeccionLeida("32", 100, "32010", 1, 6, "2", _cuadro(2_500_000)),
            SeccionLeida("32", 200, "32056", 2, 1, "2", _cuadro(2_510_000)),
        ]

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        return LinajeVersion(
            "F-18", "INE", "INE", "Libre uso", None, "mgs_32", "mgs_32.zip", "a" * 64, 1, "M-08", None,
            date(2025, 12, 15), datetime(2026, 10, 31, tzinfo=UTC),
        )  # fmt: skip


class LectorActas:
    def __init__(self, version_id: int, actas: list[ActaLeida]) -> None:
        self.version_id = version_id
        self.actas = actas

    def es_computos_ieez(self, version_id: int) -> bool:
        return version_id == self.version_id

    def actas_ieez(self, version_id: int) -> list[ActaLeida]:
        return self.actas


def _acta(fila: int, **datos: Any) -> ActaLeida:
    valores: dict[str, Any] = {
        "fila_origen": 100_000 + fila,
        "proceso": "2023-2024",
        "cargo": "ayuntamiento",
        "hoja": "AYUNTAMIENTOS",
        "fila_hoja": fila,
        "distrito_local": None,
        "municipio_ieez": "FRESNILLO",
        "seccion": 100,
        "tipo_casilla": "Básica",
        "id_casilla": None,
        "ext_contigua": None,
        "principio": "mr",
        "anulada": False,
        "lista_nominal": 500,
        "total_votos": None,
        "estatus_acta": None,
        "instalada": None,
        "votos": {"PAN": 3, "PRI": 2, "PAN_PRI": None, "NOREG": 0, "NULOS": 1},
        "marcas": {},
    }
    valores.update(datos)
    if valores["total_votos"] is None and not valores["anulada"]:
        valores["total_votos"] = sum(v for v in valores["votos"].values() if v)
    return ActaLeida(**valores)


def _actas() -> list[ActaLeida]:
    votos_2021 = {
        "PAN": 1,
        "NA": 2,
        "CAND_IND_2": 3,
        "CAND_IND_3": 3,
        "PL_1": 0,
        "NUM_VOTOS_NULOS": 0,
        "NO_REGISTRADOS": 0,
    }
    de_2021: dict[str, Any] = {
        "proceso": "2020-2021",
        "hoja": "20210720_1830_COMP_AYU_Zac",
        "tipo_casilla": "B",
        "id_casilla": 1,
        "ext_contigua": 0,
        "distrito_local": 5,
        "estatus_acta": "1",
        "instalada": True,
        "votos": votos_2021,
    }
    return [
        _acta(4, marcas={"PRI": ["valor_ilegible"]}),
        _acta(
            5, tipo_casilla="Voto Anticipado 1", seccion=None, municipio_ieez="NOCHISTLAN", lista_nominal=None
        ),
        _acta(6, seccion=140),
        _acta(7, tipo_casilla="Contigua 2", anulada=True, votos={}, total_votos=None),
        _acta(8, tipo_casilla="Móvil 1"),
        _acta(3, fila_origen=300_003, **de_2021),
        _acta(
            4,
            fila_origen=300_004,
            seccion=999,
            municipio_ieez="GUADALUPE",
            **{**de_2021, "tipo_casilla": "C"},
        ),
    ]


@pytest.fixture
def base(catalogos: None) -> dict[str, int]:
    call_command("cargar_fuentes", stdout=StringIO())
    mgs = _version("Marco geográfico electoral", "e")
    repo = RepositorioTerritorioOrm()
    repo.guardar_entidad("32", "Zacatecas", _cuadro(2_400_000, 300_000), mgs)
    for i, (cvegeo, nombre) in enumerate(
        [
            ("32010", "Fresnillo"),
            ("32017", "Guadalupe"),
            ("32034", "Nochistlán de Mejía"),
            ("32056", "Zacatecas"),
        ]
    ):
        repo.guardar_municipio(cvegeo, "32", cvegeo[2:], nombre, _cuadro(2_500_000 + i * 20_000, 10_000), mgs)
    consolidar_marco_electoral(
        mgs, repo=RepositorioMarcoOrm(), lector=LectorSecciones(mgs), transaccion=transaction.atomic
    )
    return {"mgs": mgs, "ieez": _version("Cómputos 2023-2024", "f")}


def _consolidar(version_id: int, actas: list[ActaLeida]) -> Any:
    return consolidar_computos(
        version_id,
        repo=RepositorioElectoralOrm(),
        lector=LectorActas(version_id, actas),
        transaccion=transaction.atomic,
    )


def test_de_plata_a_oro(base: dict[str, int]) -> None:
    resultado = _consolidar(base["ieez"], _actas())

    assert resultado.estado == "parcial"
    assert resultado.casillas == {("ayuntamiento", 2024): 4, ("ayuntamiento", 2021): 2}
    provisional = MarcoElectoral.objects.get(acuerdo=ACUERDO_PROVISIONAL)
    de_2021 = MarcoElectoral.objects.get(acuerdo=ACUERDO_2021)
    e2024 = Eleccion.objects.get(anio=2024)
    e2021 = Eleccion.objects.get(anio=2021)
    assert (e2024.cargo_id, e2024.marco_id, e2024.version_id, e2024.fecha_jornada) == (
        "ayuntamiento",
        provisional.pk,
        base["ieez"],
        date(2024, 6, 2),
    )
    assert e2021.marco_id == de_2021.pk

    casillas = list(Casilla.objects.filter(eleccion=e2024).select_related("seccion", "municipio__territorio"))
    basica, anticipado, fuera, anulada = casillas
    assert basica.seccion and basica.municipio and anticipado.municipio and fuera.municipio
    assert (basica.tipo_id, basica.numero, basica.seccion.seccion, basica.municipio.territorio.cvegeo) == (
        "basica",
        None,
        100,
        "32010",
    )
    votos = {
        r.opcion_boleta.clave_columna: (r.votos, r.marcas)
        for r in ResultadoCasilla.objects.filter(casilla=basica).select_related("opcion_boleta")
    }
    assert votos == {"PAN": (3, None), "PRI": (2, ["valor_ilegible"]), "NOREG": (0, None), "NULOS": (1, None)}
    assert (anticipado.tipo_id, anticipado.seccion_id, anticipado.municipio.territorio.cvegeo) == (
        "voto_anticipado",
        None,
        "32034",
    )
    assert (fuera.seccion_id, fuera.municipio.territorio.cvegeo) == (None, "32010")
    assert (anulada.anulada, anulada.total_votos, anulada.resultados.count()) == (True, None, 0)

    combinacion = OpcionBoleta.objects.get(eleccion=e2024, clave_columna="PAN_PRI")
    assert (combinacion.tipo_id, sorted(combinacion.partidos.values_list("clave", flat=True))) == (
        "combinacion",
        ["pan", "pri"],
    )
    assert set(Partido.objects.values_list("clave", flat=True)) == {"pan", "pri", "naz"}
    assert not OpcionBoleta.objects.filter(eleccion=e2021, clave_columna="CAND_IND_3").exists()
    assert not OpcionBoleta.objects.filter(clave_columna="PL_1").exists()

    secciones_2021 = list(Seccion.objects.filter(marco=de_2021).order_by("seccion"))
    assert [(s.seccion, s.geom, s.distrito_local) for s in secciones_2021] == [(100, None, 5), (999, None, 5)]
    (correspondencia,) = SeccionCorrespondencia.objects.all()
    assert (correspondencia.origen_id, correspondencia.destino.seccion, correspondencia.destino.marco_id) == (
        secciones_2021[0].pk,
        100,
        provisional.pk,
    )
    assert (correspondencia.proporcion, correspondencia.base) == (1, "numero_seccion")
    assert EquivalenciaClave.objects.filter(sistema="nombre", clave_externa="nochistlan").exists()

    carga = Carga.objects.get(version_id=base["ieez"], regla_version=REGLA_ORO)
    assert (carga.estado_id, carga.filas_leidas, carga.filas_cargadas, carga.filas_detenidas) == (
        "parcial",
        7,
        6,
        1,
    )
    reglas = set(Validacion.objects.filter(carga=carga).values_list("regla_id", flat=True))
    assert reglas == {
        "valor_fuera_catalogo",
        "seccion_fuera_del_marco",
        "columna_copiada",
        "casilla_anulada",
    }
    assert OutboxOrm.objects.filter(evento="oro.electoral_actualizado").count() == 1

    # Totales para comparar con el cómputo oficial: la anulada no cuenta y el voto anticipado va a su
    # municipio por nombre.
    salida = StringIO()
    call_command("totales_electorales", cargo="ayuntamiento", anio=2024, nivel="municipio", stdout=salida)
    filas = salida.getvalue().splitlines()
    assert filas[0] == "demarcacion,columna,votos"
    assert "32010,pan,6.00" in filas
    assert "32010,TOTAL,12.00" in filas
    assert "32034,TOTAL,6.00" in filas

    # Idempotente: la misma versión no se vuelve a cargar.
    assert _consolidar(base["ieez"], _actas()) is None
    assert Casilla.objects.count() == 6


def test_una_version_nueva_reemplaza_los_resultados(base: dict[str, int]) -> None:
    _consolidar(base["ieez"], _actas())
    nueva = _version("Cómputos 2023-2024", "a")
    _consolidar(nueva, [_acta(4, votos={"PAN": 9, "NULOS": 0})])

    eleccion = Eleccion.objects.get(anio=2024)
    assert eleccion.version_id == nueva
    (casilla,) = Casilla.objects.filter(eleccion=eleccion)
    assert list(casilla.resultados.values_list("votos", flat=True)) == [9, 0]
    assert list(OpcionBoleta.objects.filter(eleccion=eleccion).values_list("clave_columna", flat=True)) == [
        "PAN",
        "NULOS",
    ]
    assert Casilla.objects.filter(eleccion__anio=2021).count() == 2  # la otra elección no se toca


def test_casillas_mal_numeradas_por_la_fuente_conviven(base: dict[str, int]) -> None:
    marca = {"": ["identificador_repetido"]}
    resultado = _consolidar(base["ieez"], [_acta(4, marcas=marca), _acta(5, votos={"PAN": 9}, marcas=marca)])
    assert resultado.casillas == {("ayuntamiento", 2024): 2}
    assert list(Casilla.objects.values_list("marcas", flat=True)) == [["identificador_repetido"]] * 2


def test_la_basica_sin_numero_no_se_repite(base: dict[str, int]) -> None:
    _consolidar(base["ieez"], _actas()[:1])
    basica = Casilla.objects.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        Casilla.objects.create(
            eleccion=basica.eleccion,
            seccion=basica.seccion,
            municipio=basica.municipio,
            tipo_id="basica",
            total_votos=1,
            fila_origen=999,
        )


class LectorLista:
    def __init__(self, version_id: int) -> None:
        self.version_id = version_id

    def es_lista_nominal(self, version_id: int) -> bool:
        return version_id == self.version_id

    def lista_nominal(self, version_id: int) -> list[ListaNominalLeida]:
        return [
            ListaNominalLeida("32", None, 26181, 14443, 11738, 0),
            ListaNominalLeida("32", 100, 579, 296, 283, 0),
        ]

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        return LinajeVersion(
            "F-18", "INE", "INE", "Libre uso", None, "lista", "l.xlsx", "b" * 64, 1, "M-08", None,
            date(2025, 7, 3), datetime(2026, 11, 2, tzinfo=UTC),
        )  # fmt: skip


def test_lista_nominal_por_seccion(base: dict[str, int]) -> None:
    version = _version("Lista nominal por sección", "c")
    for _ in range(2):  # idempotente
        consolidar_lista_nominal(
            version,
            repo=RepositorioElectoralOrm(),
            lector=LectorLista(version),
            transaccion=transaction.atomic,
        )
    (fila,) = ListaNominalSeccion.objects.select_related("seccion")
    assert (fila.seccion.seccion, fila.fecha_corte, fila.total, fila.hombres, fila.no_binario) == (
        100,
        date(2025, 7, 3),
        579,
        296,
        0,
    )
    carga = Carga.objects.get(version_id=version, regla_version="territorial.lista_nominal-1")
    reglas = set(Validacion.objects.filter(carga=carga).values_list("regla_id", flat=True))
    assert reglas == {"clave_inexistente", "territorio_faltante_o_duplicado"}


def test_lectura_de_resultados_y_geometria(base: dict[str, int]) -> None:
    _consolidar(base["ieez"], _actas())
    assert actualizar_resultados(repo=RepositorioElectoralOrm()) == {
        Eleccion.objects.get(anio=2021).pk: 6,
        Eleccion.objects.get(anio=2024).pk: 4,
    }
    e2024 = Eleccion.objects.get(anio=2024)
    fresnillo = ResultadoTerritorio.objects.get(eleccion=e2024, nivel="municipio", clave="32010")
    # Básica de la sección 100 y la de la 140 (fuera del marco): la anulada no cuenta.
    assert (fresnillo.total_votos, fresnillo.casillas, fresnillo.anuladas) == (12, 2, 1)
    assert fresnillo.votos["pan"] == "6.000000"
    assert fresnillo.porcentajes["pan"] == "0.500000"
    assert (fresnillo.primero, fresnillo.segundo) == ("pan", "pri")
    seccion = ResultadoTerritorio.objects.get(eleccion=e2024, nivel="seccion", clave="100")
    assert (seccion.municipio, seccion.estimado) == ("32010", False)
    assert ResultadoTerritorio.objects.get(eleccion__anio=2021, nivel="seccion", clave="100").estimado

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT porcentaje FROM lectura.fuerza_territorial WHERE eleccion_id = %s AND cvegeo = '32010' "
            "AND columna = 'pan'",
            [e2024.pk],
        )
        assert cursor.fetchone() == (Decimal("0.500000"),)
        refrescar_lectura(["lectura.geometria_electoral"])
        cursor.execute(
            "SELECT nivel, clave, municipio FROM lectura.geometria_electoral WHERE nivel_detalle = 1 "
            "ORDER BY nivel, clave"
        )
        assert cursor.fetchall() == [
            ("distrito_local", 1, None),
            ("distrito_local", 6, None),
            ("seccion", 100, "32010"),
            ("seccion", 200, "32056"),
        ]


def test_importar_candidaturas_desde_csv(base: dict[str, int], tmp_path: Path) -> None:
    _consolidar(base["ieez"], _actas())
    apps.get_model("plataforma", "Actor").objects.create(clave="lalo", nombre="Lalo", tipo_id="contendiente")
    ruta = tmp_path / "candidaturas.csv"
    ruta.write_text(
        "cargo,anio,demarcacion_nivel,demarcacion_clave,partidos,opcion_columna,nombre_candidatura,actor_clave\n"
        "ayuntamiento,2024,municipio,32010,pan;pri,,Candidatura Uno,lalo\n"
        "ayuntamiento,2021,municipio,32017,,CAND_IND_2,Candidatura Dos,\n",
        encoding="utf-8",
    )
    for _ in range(2):  # repetir actualiza, no duplica
        call_command("importar_candidaturas", str(ruta), stdout=StringIO())
    uno = Candidatura.objects.get(nombre_candidatura="Candidatura Uno")
    dos = Candidatura.objects.get(nombre_candidatura="Candidatura Dos")
    assert (uno.partidos, uno.actor.clave if uno.actor else None, uno.fuente) == (
        ["pan", "pri"],
        "lalo",
        "candidaturas.csv",
    )
    assert (dos.opcion_columna, dos.eleccion.anio) == ("CAND_IND_2", 2021)

    ruta.write_text(
        "cargo,anio,demarcacion_nivel,demarcacion_clave,partidos,opcion_columna,nombre_candidatura,actor_clave\n"
        "ayuntamiento,2024,municipio,32010,mc,,Tres,\n",
        encoding="utf-8",
    )
    with pytest.raises(CommandError, match="fila 2"):
        call_command("importar_candidaturas", str(ruta), stdout=StringIO())
    assert Candidatura.objects.count() == 2
