"""Unidad: caso de uso que pasa los cómputos por casilla del IEEZ de plata a oro (E3, commit 6), con falsos
para la plata, el repositorio, la carga y los eventos. Las actas copian la forma de las reales."""

from collections.abc import Sequence
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna
from veta.ingesta.aplicacion.consultas import ActaLeida
from veta.territorial.aplicacion.consolidar_electoral import (
    ACUERDO_2021,
    REGLA_ORO,
    MarcoInexistente,
    consolidar_computos,
)
from veta.territorial.aplicacion.consolidar_marco import ACUERDO_PROVISIONAL
from veta.territorial.dominio.boleta import Opcion
from veta.territorial.puertos.electoral import (
    CasillaParaGuardar,
    EleccionParaGuardar,
    MarcoParaGuardar,
    SeccionDelMarco,
    SeccionNueva,
)

VERSION = 7
PROVISIONAL = 1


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


def _acta_2021(fila: int, **datos: Any) -> ActaLeida:
    base: dict[str, Any] = {
        "proceso": "2020-2021",
        "hoja": "20210720_1830_COMP_AYU_Zac",
        "tipo_casilla": "B",
        "id_casilla": 1,
        "ext_contigua": 0,
        "distrito_local": 5,
        "estatus_acta": "1",
        "instalada": True,
        "votos": {
            "PAN": 1,
            "NA": 2,
            "CAND_IND_1": 0,
            "CAND_IND_2": 3,
            "CAND_IND_3": 3,
            "PL_1": 0,
            "NUM_VOTOS_NULOS": 0,
            "NO_REGISTRADOS": 0,
        },
    }
    base.update(datos)
    return _acta(fila, **base)


class LectorFalso:
    def __init__(self, actas: list[ActaLeida]) -> None:
        self.actas = actas

    def es_computos_ieez(self, version_id: int) -> bool:
        return version_id == VERSION

    def actas_ieez(self, version_id: int) -> list[ActaLeida]:
        return self.actas


class RepoFalso:
    def __init__(self, *, provisional: bool = True) -> None:
        self.marcos: dict[tuple[str, str], int] = (
            {("32", ACUERDO_PROVISIONAL): PROVISIONAL} if provisional else {}
        )
        self.marcos_guardados: dict[int, MarcoParaGuardar] = {}
        self.secciones: dict[int, dict[int, SeccionDelMarco]] = {
            PROVISIONAL: {
                100: SeccionDelMarco(10, "32010", 6),
                200: SeccionDelMarco(20, "32056", 1),
            }
        }
        self.nuevas: list[SeccionNueva] = []
        self.correspondencias: list[tuple[int, int]] = []
        self.base: str | None = None
        self.elecciones: dict[int, EleccionParaGuardar] = {}
        self.resultados: dict[int, tuple[list[Opcion], list[CasillaParaGuardar]]] = {}

    def municipios_existentes(self, claves: set[str]) -> set[str]:
        return claves

    def guardar_secciones(self, marco_id: int, secciones: Sequence[Any]) -> int:
        raise AssertionError("No se usa aquí")

    def marco_id(self, cve_ent: str, acuerdo: str) -> int | None:
        return self.marcos.get((cve_ent, acuerdo))

    def secciones_del_marco(self, marco_id: int) -> dict[int, SeccionDelMarco]:
        return dict(self.secciones.get(marco_id, {}))

    def municipios_por_nombre(self, cve_ent: str) -> dict[str, str]:
        return {"fresnillo": "32010", "zacatecas": "32056", "nochistlan": "32034", "guadalupe": "32017"}

    def guardar_marco(self, marco: MarcoParaGuardar) -> int:
        marco_id = self.marcos.setdefault((marco.cve_ent, marco.acuerdo), 2 + len(self.marcos))
        self.marcos_guardados[marco_id] = marco
        return marco_id

    def guardar_secciones_sin_geometria(
        self, marco_id: int, cve_ent: str, secciones: Sequence[SeccionNueva]
    ) -> dict[int, int]:
        self.nuevas = list(secciones)
        ids = {s.seccion: 1000 + s.seccion for s in secciones}
        self.secciones[marco_id] = {
            s.seccion: SeccionDelMarco(ids[s.seccion], s.cvegeo_mun, s.distrito_local) for s in secciones
        }
        return ids

    def guardar_correspondencias(self, pares: Sequence[tuple[int, int]], base: str, metodo: str) -> int:
        self.correspondencias = list(pares)
        self.base = base
        return len(pares)

    def guardar_eleccion(self, eleccion: EleccionParaGuardar) -> int:
        for eleccion_id, guardada in self.elecciones.items():
            if (guardada.cargo, guardada.anio) == (eleccion.cargo, eleccion.anio):
                self.elecciones[eleccion_id] = eleccion
                return eleccion_id
        eleccion_id = 50 + len(self.elecciones)
        self.elecciones[eleccion_id] = eleccion
        return eleccion_id

    def reemplazar_resultados(
        self, eleccion_id: int, opciones: Sequence[Opcion], casillas: Sequence[CasillaParaGuardar]
    ) -> int:
        self.resultados[eleccion_id] = (list(opciones), list(casillas))
        return len(casillas)

    def de(self, cargo: str, anio: int) -> tuple[EleccionParaGuardar, list[Opcion], list[CasillaParaGuardar]]:
        (eleccion_id,) = [i for i, e in self.elecciones.items() if (e.cargo, e.anio) == (cargo, anio)]
        return self.elecciones[eleccion_id], *self.resultados[eleccion_id]


class CargasFalsas:
    def __init__(self, *, existente: bool = False) -> None:
        self.existente = existente
        self.registradas: list[dict[str, Any]] = []

    def carga_existente(self, version_id: int, regla: str) -> bool:
        return self.existente

    def registrar(
        self,
        version_id: int,
        regla: str,
        *,
        filas_leidas: int,
        filas_cargadas: int,
        incidencias: Sequence[IncidenciaExterna],
    ) -> str:
        self.registradas.append(
            {
                "version_id": version_id,
                "regla": regla,
                "leidas": filas_leidas,
                "cargadas": filas_cargadas,
                "incidencias": list(incidencias),
            }
        )
        if any(i.detiene_archivo for i in incidencias):
            return "detenida"
        return "parcial" if any(i.detiene_registro for i in incidencias) else "completa"

    @property
    def incidencias(self) -> list[IncidenciaExterna]:
        (registrada,) = self.registradas
        return list(registrada["incidencias"])


class OperacionFalsa:
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True


def _correr(
    actas: list[ActaLeida], repo: RepoFalso | None = None, cargas: CargasFalsas | None = None
) -> tuple[Any, RepoFalso, CargasFalsas, OperacionFalsa]:
    repo = repo or RepoFalso()
    cargas = cargas or CargasFalsas()
    operacion = OperacionFalsa()
    resultado = consolidar_computos(
        VERSION, repo=repo, lector=LectorFalso(actas), cargas=cargas, operacion=operacion
    )
    return resultado, repo, cargas, operacion


def _reglas(cargas: CargasFalsas) -> list[tuple[str, str, str]]:
    return [(i.regla, i.accion, i.alcance) for i in cargas.incidencias]


def test_cómputos_2024() -> None:
    actas = [
        _acta(4, marcas={"PRI": ["valor_ilegible"]}),
        _acta(5, tipo_casilla="Contigua 1", total_votos=7, marcas={"VTOTAL": ["suma_fuera_tolerancia"]}),
        _acta(
            6, tipo_casilla="Voto Anticipado 1", seccion=None, municipio_ieez="NOCHISTLAN", lista_nominal=None
        ),
        _acta(7, seccion=140),
        _acta(8, tipo_casilla="Contigua 2", anulada=True, votos={}, total_votos=None),
        _acta(9, tipo_casilla="Móvil 1"),
        _acta(
            4,
            fila_origen=200_005,
            cargo="diputacion",
            hoja="DIPUTACIONES",
            seccion=200,
            municipio_ieez="ZACATECAS",
            tipo_casilla="Especial RP",
            distrito_local=1,
        ),
        _acta(
            5,
            fila_origen=200_006,
            cargo="diputacion",
            hoja="DIPUTACIONES",
            seccion=None,
            municipio_ieez="",
            tipo_casilla="Voto Anticipado 1",
            distrito_local=1,
        ),
    ]
    resultado, repo, cargas, operacion = _correr(actas)

    assert resultado.estado == "parcial"
    assert resultado.casillas == {("ayuntamiento", 2024): 5, ("diputacion_local", 2024): 2}
    eleccion, opciones, casillas = repo.de("ayuntamiento", 2024)
    assert (eleccion.marco_id, eleccion.proceso, eleccion.version_id, str(eleccion.fecha_jornada)) == (
        PROVISIONAL,
        "2023-2024",
        VERSION,
        "2024-06-02",
    )
    assert [o.clave_columna for o in opciones] == ["PAN", "PRI", "PAN_PRI", "NOREG", "NULOS"]
    basica, contigua, anticipado, fuera, anulada = casillas
    assert (basica.seccion_id, basica.cvegeo_mun, basica.tipo, basica.numero, basica.fila_origen) == (
        10,
        "32010",
        "basica",
        None,
        100_004,
    )
    assert [(v.clave_columna, v.votos, v.marcas) for v in basica.votos] == [
        ("PAN", 3, ()),
        ("PRI", 2, ("valor_ilegible",)),
        ("NOREG", 0, ()),
        ("NULOS", 1, ()),
    ]
    assert (contigua.tipo, contigua.numero, contigua.marcas, contigua.total_votos) == (
        "contigua",
        1,
        ("suma_fuera_tolerancia",),
        7,
    )
    assert (anticipado.seccion_id, anticipado.cvegeo_mun, anticipado.tipo) == (
        None,
        "32034",
        "voto_anticipado",
    )
    assert (fuera.seccion_id, fuera.cvegeo_mun) == (None, "32010")
    assert (anulada.anulada, anulada.votos, anulada.total_votos) == (True, (), None)

    _, _, (rp, anticipado_dip) = repo.de("diputacion_local", 2024)
    assert (rp.principio, rp.tipo, rp.seccion_id, rp.distrito_local) == ("rp", "especial", 20, 1)
    assert (anticipado_dip.cvegeo_mun, anticipado_dip.distrito_local) == (None, 1)

    reglas = _reglas(cargas)
    assert ("valor_fuera_catalogo", "detener", "registro") in reglas
    detenida = next(i for i in cargas.incidencias if i.detiene_registro)
    assert (detenida.miembro, detenida.fila, detenida.valor_leido) == ("AYUNTAMIENTOS", 9, "Móvil 1")
    fuera_del_marco = next(i for i in cargas.incidencias if i.regla == "seccion_fuera_del_marco")
    assert "140" in fuera_del_marco.detalle and fuera_del_marco.accion == "avisar"
    assert any(i.regla == "suma_fuera_tolerancia" and "1 casilla" in i.detalle for i in cargas.incidencias)
    assert any(i.regla == "casilla_anulada" and "1 casilla" in i.detalle for i in cargas.incidencias)
    assert not any(i.regla == "clave_inexistente" for i in cargas.incidencias)
    (registrada,) = cargas.registradas
    assert (registrada["regla"], registrada["leidas"], registrada["cargadas"]) == (REGLA_ORO, 8, 7)
    assert repo.marcos_guardados == {}  # 2024 usa el marco provisional
    (evento,) = operacion.eventos
    assert (evento.nombre, evento.clave_idempotencia) == ("oro.electoral_actualizado", f"electoral:{VERSION}")


def test_cómputos_2021_con_marco_propio_y_columna_copiada() -> None:
    actas = [
        _acta_2021(3),
        _acta_2021(4, seccion=999, municipio_ieez="GUADALUPE", tipo_casilla="C", distrito_local=3),
        _acta_2021(
            3,
            fila_origen=200_003,
            cargo="gubernatura",
            hoja="20210720_1830_COMP_GOB_Zac",
            seccion=None,
            municipio_ieez="VOTOMEX",
            votos={"PAN": 1, "NUM_VOTOS_NULOS": 0, "NO_REGISTRADOS": 0},
        ),
    ]
    resultado, repo, cargas, _ = _correr(actas)

    assert resultado.estado == "completa"
    ((marco_id, marco),) = repo.marcos_guardados.items()
    assert (marco.acuerdo, marco.procesos, marco.secciones, marco.version_id) == (
        ACUERDO_2021,
        "2020-2021",
        2,
        VERSION,
    )
    assert (marco.distritos_federales, marco.distritos_locales, str(marco.vigente_desde)) == (
        None,
        2,
        "2021-06-06",
    )
    assert repo.nuevas == [SeccionNueva(100, "32010", 5), SeccionNueva(999, "32017", 3)]
    assert repo.correspondencias == [(1100, 10)]
    assert repo.base == "numero_seccion"

    eleccion, opciones, (cien, novecientos) = repo.de("ayuntamiento", 2021)
    assert eleccion.marco_id == marco_id
    assert [o.clave_columna for o in opciones] == [
        "PAN",
        "NA",
        "CAND_IND_1",
        "CAND_IND_2",
        "NUM_VOTOS_NULOS",
        "NO_REGISTRADOS",
    ]
    assert opciones[1].partidos == ("naz",)
    assert (cien.seccion_id, cien.cvegeo_mun, cien.tipo, cien.distrito_local) == (1100, "32010", "basica", 5)
    assert (novecientos.seccion_id, novecientos.cvegeo_mun, novecientos.tipo, novecientos.numero) == (
        1999,
        "32017",
        "contigua",
        1,
    )
    assert "CAND_IND_3" not in {v.clave_columna for v in cien.votos}

    _, _, (votomex,) = repo.de("gubernatura", 2021)
    assert (votomex.tipo, votomex.seccion_id, votomex.cvegeo_mun) == ("extranjero", None, None)

    reglas = _reglas(cargas)
    assert ("columna_copiada", "avisar", "archivo") in reglas
    copia = next(i for i in cargas.incidencias if i.regla == "columna_copiada")
    assert "CAND_IND_3" in copia.detalle and "CAND_IND_2" in copia.detalle
    sin_correspondencia = next(i for i in cargas.incidencias if i.regla == "seccion_fuera_del_marco")
    assert "999" in sin_correspondencia.detalle
    assert not any(i.regla == "clave_inexistente" for i in cargas.incidencias)


def test_votos_en_una_columna_de_reserva_detienen_la_carga() -> None:
    actas = [_acta_2021(3, votos={"PAN": 1, "PL_1": 2, "NUM_VOTOS_NULOS": 0, "NO_REGISTRADOS": 0})]
    resultado, repo, cargas, operacion = _correr(actas)
    assert resultado.estado == "detenida"
    assert ("columna_reservada_con_votos", "detener", "archivo") in _reglas(cargas)
    assert (repo.elecciones, repo.marcos_guardados, operacion.eventos) == ({}, {}, [])


def test_un_encabezado_desconocido_detiene_la_carga() -> None:
    resultado, repo, cargas, _ = _correr([_acta(4, votos={"PAN": 1, "OTRA COSA": 2})])
    assert resultado.estado == "detenida"
    assert ("formato_no_admitido", "detener", "archivo") in _reglas(cargas)
    assert repo.elecciones == {}


def test_casillas_repetidas_se_detienen_todas() -> None:
    resultado, repo, cargas, _ = _correr([_acta(4), _acta(5), _acta(6, tipo_casilla="Contigua 1")])
    assert resultado.estado == "parcial"
    detenidas = [i.fila for i in cargas.incidencias if i.regla == "registro_duplicado"]
    assert detenidas == [4, 5]
    _, _, casillas = repo.de("ayuntamiento", 2024)
    assert [c.fila_origen for c in casillas] == [100_006]


def test_un_nombre_que_no_se_liga_se_avisa() -> None:
    _, repo, cargas, _ = _correr(
        [_acta(4, seccion=None, tipo_casilla="Voto Anticipado 1", municipio_ieez="ATLANTIS")]
    )
    _, _, (casilla,) = repo.de("ayuntamiento", 2024)
    assert casilla.cvegeo_mun is None
    aviso = next(i for i in cargas.incidencias if i.regla == "clave_inexistente")
    assert "ATLANTIS" in aviso.detalle


def test_sin_marco_provisional_se_reintenta() -> None:
    with pytest.raises(MarcoInexistente):
        _correr([_acta(4)], repo=RepoFalso(provisional=False))


def test_una_version_ya_consolidada_no_se_repite() -> None:
    resultado, repo, cargas, operacion = _correr([_acta(4)], cargas=CargasFalsas(existente=True))
    assert resultado is None
    assert (repo.elecciones, cargas.registradas, operacion.eventos) == ({}, [], [])


def test_una_version_que_no_es_del_ieez_no_hace_nada() -> None:
    repo = RepoFalso()
    resultado = consolidar_computos(
        VERSION + 1,
        repo=repo,
        lector=LectorFalso([_acta(4)]),
        cargas=CargasFalsas(),
        operacion=OperacionFalsa(),
    )
    assert resultado is None


def test_identificador_repetido_con_contenido_distinto_pasa() -> None:
    # Fresnillo 2021, sección 194: plata ya marcó las dos actas como casillas distintas mal numeradas.
    marca = {"": ["identificador_repetido"]}
    resultado, repo, cargas, _ = _correr(
        [_acta(4, marcas=marca), _acta(5, votos={"PAN": 9, "NULOS": 0}, marcas=marca)]
    )
    assert resultado.estado == "completa"
    _, _, casillas = repo.de("ayuntamiento", 2024)
    assert [(c.fila_origen, c.marcas) for c in casillas] == [
        (100_004, ("identificador_repetido",)),
        (100_005, ("identificador_repetido",)),
    ]
    aviso = next(i for i in cargas.incidencias if i.regla == "registro_duplicado")
    assert aviso.accion == "avisar" and "2 casillas" in aviso.detalle
