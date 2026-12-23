"""Unidad: contenido de las cuatro vistas y casos de uso de la exportación (E5, sesión 3; RT-08, R7, L-05).

Con un lector, un repositorio, un impresor y un almacén falsos. Los valores esperados se calculan desde los
mismos datos falsos con las reglas del dominio, nunca a mano.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from veta.entregables.aplicacion.contenido import armar
from veta.entregables.aplicacion.exportar import generar, solicitar
from veta.entregables.dominio.entregable import (
    LEYENDA_ESCENARIO,
    NOTA_R10,
    TOPE_CITABLES,
    TOPE_DESTACADOS,
    TOPE_HALLAZGOS,
    TOPE_PRIORIDAD,
    Cita,
    EnVeda,
    Fuente,
    NoEncontrado,
    NoExportable,
    Solicitud,
    Tabla,
    componente_dominante,
    huella,
    marca,
    ordenar_hallazgos,
    textos_fuentes,
)
from veta.entregables.puertos.entregables import (
    Ajustes,
    CifraBasica,
    CitableLeido,
    CitaLeida,
    DemandaMunicipioLeida,
    DestacadoLeido,
    DiscursoLeido,
    ElectoralLeido,
    EscenarioLeido,
    EvidenciaLeida,
    ExportacionLeida,
    FuerzaLeida,
    HallazgoLeido,
    MunicipioLeido,
    PrioridadLeida,
    ResultadoLeido,
    VisitasLeidas,
)
from veta.plataforma.aplicacion import operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso

HOY = date(2026, 11, 5)
CAMPANA = 7
PESOS = {
    "oportunidad": Decimal(40),
    "peso_electoral": Decimal(25),
    "necesidad": Decimal(20),
    "deficit_atencion": Decimal(15),
}
AJUSTES = Ajustes(fecha_jornada=None, dias_veda=3, pesos=PESOS, version_parametros=4)
FUENTES = {
    1: Fuente("INEGI", "Marco Geoestadístico 2025", date(2025, 1, 1), None),
    2: Fuente("INEGI", "Encuesta Intercensal 2025", date(2025, 3, 15), None),
    3: Fuente("IEEZ", "Cómputos 2024", None, date(2024, 6, 9)),
}


def _hallazgo(n: int, **cambios: Any) -> HallazgoLeido:
    base: dict[str, Any] = {
        "hallazgo_id": f"r-{n}",
        "estado": "revisado",
        "caducado": False,
        "confianza": ("alta", "media", "baja")[n % 3],
        "fecha": HOY - timedelta(days=n),
        "oracion": f"Oración {n}",
        "tipo": ("extremo_estatal", "tema_vacio")[n % 2],
        "tipo_nombre": ("Extremo en el estado", "Tema vacío")[n % 2],
        "tipo_orden": (10, 4)[n % 2],
        "caducidad": HOY + timedelta(days=30),
        "marcas": (),
        "evidencia": (
            (EvidenciaLeida("indicador_valor", f"v{n}", 100 + n),)
            if n % 2 == 0
            else (EvidenciaLeida("afirmacion", f"a{n}", 200 + n),)
        ),
    }
    base.update(cambios)
    return HallazgoLeido(**base)


class LectorFalso:
    def __init__(self) -> None:
        self.nombre_campana: str | None = "Campaña A"
        self.municipios = {
            "32010": MunicipioLeido(
                "32010",
                "Fresnillo",
                "Fresnillo",
                Decimal("4947.6"),
                311,
                CifraBasica("Población total", Decimal(240532), "personas", "2025", 2),
                1,
            )
        }
        self.lista_destacados = [
            DestacadoLeido(
                f"I-{i}",
                f"Indicador {i}",
                ("extremo_alto", "cambio_fuerte")[i % 2],
                f"Explica {i}",
                (),
                2,
                i == 5,
            )
            for i in range(TOPE_DESTACADOS + 1)
        ]
        self.lista_citables = [CitableLeido(f"tema{i}", f"Frase {i}", (2,)) for i in range(TOPE_CITABLES + 2)]
        self.lista_hallazgos = [_hallazgo(n) for n in range(1, TOPE_HALLAZGOS + 3)]
        self.electoral_leido: ElectoralLeido | None = ElectoralLeido(
            "Ayuntamiento 2024", 3, "pri", Decimal("41.2"), True, "disputa", Decimal("39.9"), False
        )
        self.lista_prioridades = [
            PrioridadLeida(
                f"320{i:02d}",
                f"Municipio {i:02d}",
                ("base", "disputa", "recuperable", "perdida", None)[i % 5],
                None if i == 3 else Decimal(i * 3),
                {
                    "oportunidad": Decimal(i % 4) / 4,
                    "peso_electoral": Decimal("0.5"),
                    "necesidad": None if i == 3 else Decimal("0.2"),
                    "deficit_atencion": Decimal(i % 2),
                },
                ("atendido", "ignorado")[i % 2],
                i == 4,
                False,
            )
            for i in range(1, 15)
        ]
        self.escenario_leido: EscenarioLeido | None = EscenarioLeido(
            9,
            "PRI con PAN",
            "Ayuntamiento 2024",
            3,
            ("pri", "pan"),
            {"pan": "50"},
            "proporcional",
            "Supuestos",
        )
        self.resultados = [
            ResultadoLeido("estado", "32", "Zacatecas", False, Decimal("-1200.4"), False),
            *(
                ResultadoLeido(
                    "municipio", f"320{i:02d}", f"M{i:02d}", i % 3 == 0, Decimal(i * 10 - 25), i == 2
                )
                for i in range(1, 8)
            ),
        ]

    def campana(self, campana_id: int) -> str | None:
        return self.nombre_campana if campana_id == CAMPANA else None

    def municipio(self, cvegeo: str) -> MunicipioLeido | None:
        return self.municipios.get(cvegeo)

    def destacados(self, campana_id: int, cvegeo: str) -> list[DestacadoLeido]:
        return list(self.lista_destacados)

    def citables(self, cvegeo: str) -> list[CitableLeido]:
        return list(self.lista_citables)

    def hallazgos(
        self, campana_id: int, *, cvegeo: str | None = None, ids: tuple[str, ...] | None = None
    ) -> list[HallazgoLeido]:
        if ids is not None:
            return [h for h in self.lista_hallazgos if h.hallazgo_id in ids]
        return [h for h in self.lista_hallazgos if h.estado == "revisado" and not h.caducado]

    def hallazgos_de_actor(self, campana_id: int, actor: str) -> list[HallazgoLeido]:
        return []

    def fuerza_electoral(self, actor: str) -> list[FuerzaLeida]:
        return []

    def cita(self, evidencia: EvidenciaLeida) -> CitaLeida | None:
        if evidencia.tipo == "indicador_valor":
            return CitaLeida(
                Cita("INEGI · Encuesta Intercensal 2025", None, False, "periodo 2025"), version_id=2
            )
        return CitaLeida(Cita("El Sol", HOY, True, "§2"), medio="El Sol")

    def electoral(self, campana_id: int, cvegeo: str) -> ElectoralLeido | None:
        return self.electoral_leido

    def prioridades(self, campana_id: int) -> list[PrioridadLeida]:
        return list(self.lista_prioridades)

    def versiones_diagnostico(self, campana_id: int) -> list[int]:
        return [3, 2]

    def escenario(self, campana_id: int, escenario_id: int) -> EscenarioLeido | None:
        e = self.escenario_leido
        return e if e is not None and e.id == escenario_id else None

    def resultados_escenario(self, campana_id: int, escenario_id: int) -> list[ResultadoLeido]:
        return list(self.resultados)

    def fuentes(self, version_ids: Iterable[int]) -> list[Fuente]:
        return [FUENTES[v] for v in set(version_ids) if v in FUENTES]

    # E11, sesión 3: resumen informativo (vacío aquí; lo llena `test_resumen_informativo`)
    def temas_citables(self, cve_ent: str) -> list[str]:
        return []

    def discurso(self, cvegeo: str) -> DiscursoLeido:
        return DiscursoLeido(0, 0, 0, None, None, (), (), ())

    def demanda(self, campana_id: int, cvegeo: str, hoy: date) -> DemandaMunicipioLeida:
        return DemandaMunicipioLeida(12, None, hoy, 0, 0, ())

    def visitas(self, campana_id: int, cvegeo: str) -> VisitasLeidas:
        return VisitasLeidas(None, ())


# ----------------------------------------------------------------------------------- resumen municipal


def _resumen(lector: LectorFalso, ajustes: Ajustes = AJUSTES, formato: str = "pdf") -> Any:
    s = Solicitud("resumen_municipal", formato, "Equipo de gira", cvegeo="32010")
    return armar(CAMPANA, s, hoy=HOY, ajustes=ajustes, lector=lector)


def test_resumen_lleva_marca_fuentes_y_topes() -> None:
    lector = LectorFalso()
    c = _resumen(lector)
    d = c.datos
    assert d["encabezado"]["marca"] == marca("Campaña A", HOY)
    assert d["encabezado"]["destinatario"] == "Equipo de gira"
    assert (len(d["destacados"]), d["destacados_mas"]) == (
        TOPE_DESTACADOS,
        len(lector.lista_destacados) - TOPE_DESTACADOS,
    )
    assert d["destacados"][0]["indicador"] == "Indicador 5"  # el de necesidad va primero
    assert (len(d["citables"]), d["citables_mas"]) == (
        TOPE_CITABLES,
        len(lector.lista_citables) - TOPE_CITABLES,
    )
    esperados = [h.hallazgo_id for h in ordenar_hallazgos(lector.lista_hallazgos)][:TOPE_HALLAZGOS]
    assert [h["hallazgo_id"] for h in d["hallazgos"]] == esperados
    assert d["hallazgos_mas"] == len(lector.lista_hallazgos) - TOPE_HALLAZGOS
    assert d["electoral"]["ganador"] == "pri" and d["estimado"] is True  # la marca se hereda
    assert c.fuentes == textos_fuentes(FUENTES.values(), ["Medio: El Sol"])
    assert d["fuentes"] == list(c.fuentes)
    assert c.tabla is None and c.con_encuestas is False


def test_resumen_de_un_municipio_que_no_existe() -> None:
    with pytest.raises(NoEncontrado):
        armar(
            CAMPANA,
            Solicitud("resumen_municipal", "pdf", "Equipo", cvegeo="32999"),
            hoy=HOY,
            ajustes=AJUSTES,
            lector=LectorFalso(),
        )


def test_un_hallazgo_con_encuesta_bloquea_el_resumen_en_la_veda() -> None:
    lector = LectorFalso()
    lector.lista_hallazgos[0] = _hallazgo(
        1, confianza="alta", evidencia=(EvidenciaLeida("encuesta_resultado", "e1", 9),)
    )
    en_veda = replace(AJUSTES, fecha_jornada=HOY + timedelta(days=2))
    with pytest.raises(EnVeda):
        _resumen(lector, en_veda)
    assert _resumen(lector, replace(AJUSTES, fecha_jornada=HOY + timedelta(days=4))).con_encuestas is True


# ------------------------------------------------------------------------------------------ hallazgos


def test_hallazgos_agrupados_por_tipo_con_sus_citas() -> None:
    lector = LectorFalso()
    lector.lista_hallazgos.append(_hallazgo(50, estado="borrador"))
    c = armar(CAMPANA, Solicitud("hallazgos", "png", "Candidato"), hoy=HOY, ajustes=AJUSTES, lector=lector)
    grupos = c.datos["grupos"]
    exportables = [h for h in lector.lista_hallazgos if h.estado == "revisado"]
    orden_tipos = sorted({(h.tipo_orden, h.tipo_nombre) for h in exportables})
    assert [g["nombre"] for g in grupos] == [nombre for _, nombre in orden_tipos]
    assert sum(len(g["hallazgos"]) for g in grupos) == c.datos["total"] == len(exportables)
    impreso = next(h for g in grupos for h in g["hallazgos"] if h["hallazgo_id"] == "r-1")
    assert impreso["citas"] == [Cita("El Sol", HOY, True, "§2").texto()]


def test_una_seleccion_con_un_borrador_no_se_exporta() -> None:
    lector = LectorFalso()
    lector.lista_hallazgos.append(_hallazgo(50, estado="borrador"))
    with pytest.raises(NoExportable, match="r-50"):
        armar(
            CAMPANA,
            Solicitud("hallazgos", "pdf", "Equipo", hallazgos=("r-1", "r-50")),
            hoy=HOY,
            ajustes=AJUSTES,
            lector=lector,
        )


# ---------------------------------------------------------------------------------------- diagnóstico


def test_diagnostico_cuenta_segmentos_y_ordena_la_prioridad() -> None:
    lector = LectorFalso()
    c = armar(CAMPANA, Solicitud("diagnostico", "csv", "Equipo"), hoy=HOY, ajustes=AJUSTES, lector=lector)
    d = c.datos
    filas = lector.lista_prioridades
    for segmento in ("base", "disputa", "recuperable", "perdida"):
        assert d["segmentos"][segmento] == sum(f.segmento == segmento for f in filas)
    assert d["segmentos"]["sin_segmento"] == sum(f.segmento is None for f in filas)
    con_indice = sorted((f for f in filas if f.indice is not None), key=lambda f: (-f.indice, f.nombre))  # type: ignore[operator]
    assert [p["cvegeo"] for p in d["prioritarios"]] == [f.cvegeo for f in con_indice[:TOPE_PRIORIDAD]]
    primero = con_indice[0]
    assert d["prioritarios"][0]["componente"] == componente_dominante(primero.componentes, PESOS)
    assert d["nota"] == NOTA_R10 and d["estimado"] is True
    assert isinstance(c.tabla, Tabla) and len(c.tabla.filas) == len(filas)
    assert c.fuentes == textos_fuentes([FUENTES[2], FUENTES[3]])


def test_diagnostico_sin_calculo_de_la_campana() -> None:
    lector = LectorFalso()
    lector.lista_prioridades = []
    with pytest.raises(NoEncontrado):
        armar(CAMPANA, Solicitud("diagnostico", "pdf", "Equipo"), hoy=HOY, ajustes=AJUSTES, lector=lector)


# ---------------------------------------------------------------------------------------- escenarios


def test_escenario_con_marcador_leyenda_y_tabla() -> None:
    lector = LectorFalso()
    c = armar(
        CAMPANA,
        Solicitud("escenarios", "xlsx", "Equipo", escenario_id=9),
        hoy=HOY,
        ajustes=AJUSTES,
        lector=lector,
    )
    municipios = [r for r in lector.resultados if r.nivel == "municipio"]
    assert c.datos["marcador"] == {
        "gana": sum(r.gana for r in municipios),
        "no_gana": sum(not r.gana for r in municipios),
        "total": len(municipios),
    }
    assert c.datos["leyenda"] == LEYENDA_ESCENARIO
    assert c.datos["estado"]["gana"] is False
    assert c.datos["estimado"] is True
    assert c.tabla is not None and len(c.tabla.filas) == len(municipios)
    with pytest.raises(NoEncontrado):
        armar(
            CAMPANA,
            Solicitud("escenarios", "pdf", "E", escenario_id=99),
            hoy=HOY,
            ajustes=AJUSTES,
            lector=lector,
        )


# --------------------------------------------------------------------------------- casos de uso


class RepoFalso:
    def __init__(self) -> None:
        self.filas: dict[int, ExportacionLeida] = {}

    def crear(self, campana_id: int, solicitud: Solicitud, usuario_id: int | None) -> int:
        nuevo = len(self.filas) + 1
        self.filas[nuevo] = ExportacionLeida(
            nuevo, campana_id, solicitud, "encolada", (), datetime(2026, 11, 5, tzinfo=UTC), usuario_id
        )
        return nuevo

    def leer(self, campana_id: int, exportacion_id: int) -> ExportacionLeida | None:
        e = self.filas.get(exportacion_id)
        return e if e is not None and e.campana_id == campana_id else None

    def listar(self, campana_id: int, limite: int) -> list[ExportacionLeida]:
        return [e for e in self.filas.values() if e.campana_id == campana_id][:limite]

    def terminar(
        self,
        exportacion_id: int,
        *,
        ruta: str,
        sha256: str,
        bytes_: int,
        fuentes: tuple[str, ...],
        ahora: datetime,
        versiones: tuple[int, ...] = (),
    ) -> None:
        e = self.filas[exportacion_id]
        self.filas[exportacion_id] = replace(
            e, estado="lista", ruta=ruta, sha256=sha256, bytes=bytes_, fuentes=fuentes, terminado_en=ahora
        )

    def fallar(self, exportacion_id: int, error: str, ahora: datetime) -> None:
        self.filas[exportacion_id] = replace(
            self.filas[exportacion_id], estado="fallida", error=error, terminado_en=ahora
        )


class ColaFalsa:
    def __init__(self) -> None:
        self.pedidas: list[tuple[int, int, int | None]] = []

    def encolar(self, exportacion_id: int, campana_id: int, usuario_id: int | None) -> None:
        self.pedidas.append((exportacion_id, campana_id, usuario_id))


class ImpresorFalso:
    def __init__(self) -> None:
        self.impresos: list[tuple[Mapping[str, object], str]] = []

    def imprimir(self, datos: Mapping[str, object], formato: str) -> bytes:
        self.impresos.append((datos, formato))
        return f"{formato}:{datos['tipo']}".encode()


class TabuladorFalso:
    def __init__(self) -> None:
        self.tablas: list[tuple[Tabla, str, tuple[str, ...], Mapping[str, str]]] = []

    def tabular(
        self, tabla: Tabla, *, formato: str, encabezado: tuple[str, ...], acerca: Mapping[str, str]
    ) -> bytes:
        self.tablas.append((tabla, formato, encabezado, acerca))
        return f"{formato}:{len(tabla.filas)}".encode()


class AlmacenFalso:
    def __init__(self) -> None:
        self.archivos: dict[str, bytes] = {}

    def guardar(self, campana_id: int, nombre: str, contenido: bytes) -> str:
        ruta = f"{campana_id}/{nombre}"
        self.archivos[ruta] = contenido
        return ruta

    def borrar(self, ruta: str) -> None:
        self.archivos.pop(ruta, None)


@pytest.fixture
def bitacora() -> Iterator[BitacoraFalsa]:
    anteriores = operacion.servicios_actuales()
    falsa = BitacoraFalsa()
    operacion.configurar(outbox=OutboxFalso(), bitacora=falsa, avisos=AvisosFalsos())
    yield falsa
    operacion.restaurar(anteriores)


def _generar(
    repo: RepoFalso, id_: int, lector: LectorFalso, ajustes: Ajustes = AJUSTES, **puertos: Any
) -> Any:
    return generar(
        CAMPANA,
        id_,
        hoy=HOY,
        ahora=datetime(2026, 11, 5, 15, 30, 12, tzinfo=UTC),
        ajustes=ajustes,
        lector=lector,
        repo=repo,
        impresor=puertos.get("impresor", ImpresorFalso()),
        tabulador=puertos.get("tabulador", TabuladorFalso()),
        almacen=puertos.get("almacen", AlmacenFalso()),
    )


def test_solicitar_valida_registra_y_encola() -> None:
    repo, cola, lector = RepoFalso(), ColaFalsa(), LectorFalso()
    s = Solicitud("resumen_municipal", "pdf", "Equipo", cvegeo="32010")
    id_ = solicitar(CAMPANA, s, usuario_id=5, hoy=HOY, ajustes=AJUSTES, lector=lector, repo=repo, cola=cola)
    assert repo.filas[id_].estado == "encolada" and cola.pedidas == [(id_, CAMPANA, 5)]
    with pytest.raises(NoEncontrado):
        solicitar(
            CAMPANA,
            replace(s, cvegeo="32999"),
            usuario_id=5,
            hoy=HOY,
            ajustes=AJUSTES,
            lector=lector,
            repo=repo,
            cola=cola,
        )
    assert len(repo.filas) == 1 and len(cola.pedidas) == 1  # lo inválido no se registra ni se encola


def test_generar_pdf_guarda_con_huella_y_deja_bitacora(bitacora: BitacoraFalsa) -> None:
    repo, lector, impresor, almacen = RepoFalso(), LectorFalso(), ImpresorFalso(), AlmacenFalso()
    id_ = repo.crear(CAMPANA, Solicitud("resumen_municipal", "pdf", "Equipo", cvegeo="32010"), 5)
    hecha = _generar(repo, id_, lector, impresor=impresor, almacen=almacen)
    assert hecha.estado == "lista"
    datos, formato = impresor.impresos[0]
    assert formato == "pdf" and datos["formato"] == "pdf"
    contenido = almacen.archivos[hecha.ruta]
    assert hecha.ruta == f"{CAMPANA}/veta-resumen_municipal-32010-20261105-153012.pdf"
    assert (hecha.sha256, hecha.bytes) == (huella(contenido), len(contenido))
    assert hecha.fuentes == tuple(datos["fuentes"])  # type: ignore[arg-type]
    (entrada,) = bitacora.entradas
    assert (
        entrada.accion,
        entrada.objeto_tipo,
        entrada.objeto_id,
        entrada.campana_id,
        entrada.usuario_id,
    ) == (
        "exportacion",
        "exportacion",
        id_,
        CAMPANA,
        5,
    )
    assert entrada.detalle == {"tipo": "resumen_municipal", "formato": "pdf", "sha256": hecha.sha256}
    assert _generar(repo, id_, lector) is None  # ya está lista: no se repite


def test_generar_tabla_lleva_marca_destinatario_y_fuentes_arriba(bitacora: BitacoraFalsa) -> None:
    repo, lector, tabulador = RepoFalso(), LectorFalso(), TabuladorFalso()
    id_ = repo.crear(CAMPANA, Solicitud("diagnostico", "xlsx", "Coordinación"), 5)
    hecha = _generar(repo, id_, lector, tabulador=tabulador)
    _, formato, encabezado, acerca = tabulador.tablas[0]
    assert formato == "xlsx" and hecha.estado == "lista"
    assert encabezado[0] == marca("Campaña A", HOY)
    assert "Para: Coordinación" in encabezado
    assert encabezado[-1] == "Fuentes: " + "; ".join(hecha.fuentes)
    assert acerca["Destinatario"] == "Coordinación" and acerca["Marca"] == marca("Campaña A", HOY)


def test_si_al_generar_ya_es_veda_la_exportacion_falla_sin_archivo(bitacora: BitacoraFalsa) -> None:
    repo, lector, almacen = RepoFalso(), LectorFalso(), AlmacenFalso()
    lector.lista_hallazgos = [_hallazgo(1, evidencia=(EvidenciaLeida("encuesta", "e1", 9),))]
    id_ = repo.crear(CAMPANA, Solicitud("hallazgos", "pdf", "Equipo"), 5)
    hecha = _generar(repo, id_, lector, replace(AJUSTES, fecha_jornada=HOY), almacen=almacen)
    assert hecha.estado == "fallida" and "veda" in hecha.error
    assert almacen.archivos == {} and bitacora.entradas == []
