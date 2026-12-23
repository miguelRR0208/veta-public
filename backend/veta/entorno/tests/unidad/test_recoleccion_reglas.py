"""Parámetros, semillas y piezas sueltas de la recolección (E10)."""

import csv
from collections.abc import Sequence
from dataclasses import fields
from pathlib import Path

import pytest

from veta.entorno.aplicacion.sembrar_recoleccion import Semillas, ServiciosActores, sembrar
from veta.entorno.dominio import semillas
from veta.entorno.dominio.lotes import empaquetar, siguiente_lote_id
from veta.entorno.dominio.parametros import ParametrosInvalidos, ParametrosRecoleccion, leer_parametros
from veta.entorno.dominio.semillas import SemillaBusqueda, SemillaMedio, SemillaSector, SemillaTema
from veta.entorno.dominio.texto import doc_id_prensa, huella, patron_de_actor
from veta.plataforma.aplicacion.catalogo_actores import ActorDelCatalogo, ActorNuevo

SEMILLAS = Path(__file__).resolve().parents[4] / "catalogos" / "discurso"


def _csv(nombre: str) -> list[dict[str, str]]:
    with (SEMILLAS / nombre).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# ---- parámetros


def test_la_semilla_trae_todos_los_parametros() -> None:
    p = leer_parametros(_csv("parametros.csv"))
    assert {f.name for f in fields(ParametrosRecoleccion)} == {f["parametro"] for f in _csv("parametros.csv")}
    assert p.carpetas_columna


@pytest.mark.parametrize(
    "cambio",
    [
        {"umbral_misma_pieza": "0.40"},  # por debajo del de derivada
        {"umbral_cita": "1.5"},
        {"tejas_k": "0"},
        {"palabras_lote": "nueve mil"},
    ],
)
def test_un_parametro_imposible_detiene_la_lectura(cambio: dict[str, str]) -> None:
    filas = [{**f, "valor": cambio.get(f["parametro"], f["valor"])} for f in _csv("parametros.csv")]
    with pytest.raises(ParametrosInvalidos):
        leer_parametros(filas)


def test_un_parametro_que_falta_sobra_o_se_repite_detiene_la_lectura() -> None:
    filas = _csv("parametros.csv")
    with pytest.raises(ParametrosInvalidos):
        leer_parametros(filas[1:])
    with pytest.raises(ParametrosInvalidos):
        leer_parametros([*filas, {"parametro": "otro", "valor": "1"}])
    with pytest.raises(ParametrosInvalidos):
        leer_parametros([*filas, filas[0]])


# ---- texto y lotes


def test_el_id_de_prensa_es_el_del_prototipo() -> None:
    assert doc_id_prensa("Título", "Medio") == "p-" + huella("Título", "Medio")
    assert doc_id_prensa("TÍTULO!", "medio") == doc_id_prensa("titulo", "Medio")


def test_sin_patrones_no_hay_forma_de_reconocer_al_actor() -> None:
    assert patron_de_actor([]) is None and patron_de_actor([" "]) is None


def test_un_documento_mas_largo_que_el_lote_va_solo() -> None:
    lotes = empaquetar([("a", 50), ("b", 500), ("c", 50)], ["t"], 100)
    assert [x.documentos for x in lotes] == [[("a", 50)], [("b", 500)], [("c", 50)]]
    assert [x.titulares for x in lotes] == [[], [], ["t"]]


def test_sin_documentos_con_texto_no_hay_lote_ni_para_los_titulares() -> None:
    assert empaquetar([], ["t"], 100) == []


def test_los_ids_de_lote_siguen_por_tipo_y_anio() -> None:
    assert siguiente_lote_id("prensa", 2026, []) == "prensa-2026-0001"
    existentes = ["prensa-2026-0007", "prensa-2025-0099", "video-2026-0010", "prensa_012"]
    assert siguiente_lote_id("prensa", 2026, existentes) == "prensa-2026-0008"


# ---- semillas


def test_las_busquedas_salen_de_google_news_y_de_cada_sitio_de_wordpress() -> None:
    medios = semillas.medios(_csv("medios.csv"))
    b = semillas.busquedas(_csv("busquedas.csv"), _csv("terminos_wp.csv"), medios)
    sitios = [m.dominio for m in medios if m.metodo == "wp_api"]
    assert len([x for x in b if x.mecanismo == "google_news"]) == len(_csv("busquedas.csv"))
    assert len([x for x in b if x.mecanismo == "wordpress"]) == len(_csv("terminos_wp.csv")) * len(sitios)
    assert all(x.sitio in sitios for x in b if x.mecanismo == "wordpress")


def test_los_medios_bloqueados_se_leen_solo_por_google_news_y_el_propio_queda_marcado() -> None:
    filas = _csv("medios.csv")
    medios = {m.nombre: m for m in semillas.medios(filas)}
    for f in filas:
        m = medios[f["medio"]]
        assert m.lectura_automatica is (f["metodo"] != "bloqueado")
        assert m.es_propio is (f["medio_propio"] == "si")


def test_un_metodo_desconocido_no_se_siembra() -> None:
    with pytest.raises(semillas.SemillaInvalida):
        semillas.medios([{"medio": "X", "dominio": "x.mx", "medio_propio": "no", "metodo": "telepatia"}])


def test_el_vocabulario_se_parte_por_comas() -> None:
    assert semillas.vocabulario("Lalo Arriaga, Fresnillo,\nGuardia Nacional.") == [
        "Lalo Arriaga",
        "Fresnillo",
        "Guardia Nacional",
    ]


class _RepoFalso:
    def __init__(self) -> None:
        self.busquedas: dict[tuple[str, str | None, str], tuple[int | None, bool]] = {}
        self.medios: dict[str, int | None] = {}
        self.temas: set[str] = set()
        self.sectores: set[str] = set()

    def asegurar_busqueda(self, s: SemillaBusqueda, actor_id: int | None, activa: bool) -> bool:
        k = (s.mecanismo, s.sitio, s.consulta)
        nueva = k not in self.busquedas
        self.busquedas.setdefault(k, (actor_id, activa))
        return nueva

    def asegurar_medio(self, s: SemillaMedio, propio_de_id: int | None) -> bool:
        nuevo = s.clave not in self.medios
        self.medios.setdefault(s.clave, propio_de_id)
        return nuevo

    def asegurar_sector(self, s: SemillaSector) -> bool:
        nuevo = s.clave not in self.sectores
        self.sectores.add(s.clave)
        return nuevo

    def asegurar_tema(self, s: SemillaTema) -> bool:
        nuevo = s.clave not in self.temas
        self.temas.add(s.clave)
        return nuevo


def _actores_falsos(sin: set[str]) -> tuple[ServiciosActores, dict[str, ActorDelCatalogo]]:
    cat: dict[str, ActorDelCatalogo] = {}

    def sembrar_actores(nuevos: Sequence[ActorNuevo]) -> None:
        for a in nuevos:
            if a.clave not in sin and a.clave not in cat:
                cat[a.clave] = ActorDelCatalogo(len(cat) + 1, a.clave, a.nombre, a.tipo, a.activo)

    return (
        ServiciosActores(
            sembrar=sembrar_actores, completar_patrones=lambda p: [], catalogo=lambda: dict(cat)
        ),
        cat,
    )


def _semillas() -> Semillas:
    medios = semillas.medios(_csv("medios.csv"))
    return Semillas(
        actores=semillas.actores(_csv("actores.csv")),
        medios=medios,
        temas=semillas.temas(_csv("temas.csv")),
        busquedas=semillas.busquedas(_csv("busquedas.csv"), _csv("terminos_wp.csv"), medios),
        sectores=semillas.sectores(_csv("sectores.csv")),
    )


def test_la_siembra_es_idempotente_y_liga_el_medio_propio_al_aspirante() -> None:
    s = _semillas()
    servicios, cat = _actores_falsos(set())
    repo = _RepoFalso()
    r1 = sembrar(s, repo=repo, actores=servicios)
    r2 = sembrar(s, repo=repo, actores=servicios)
    assert (r1.busquedas_creadas, r1.medios_creados, r1.temas_creados) == (
        len({(b.mecanismo, b.sitio, b.consulta) for b in s.busquedas}),
        len(s.medios),
        len(s.temas),
    )
    assert (r2.actores_creados, r2.busquedas_creadas, r2.medios_creados, r2.temas_creados) == (0, 0, 0, 0)
    aspirante = next(a.clave for a in s.actores if a.es_aspirante)
    propios = {m.clave for m in s.medios if m.es_propio}
    assert {k: v for k, v in repo.medios.items() if v is not None} == {k: cat[aspirante].id for k in propios}


def test_una_busqueda_de_un_actor_fuera_del_catalogo_no_se_crea_y_se_informa() -> None:
    s = _semillas()
    falta = s.busquedas[0].actor
    servicios, _ = _actores_falsos({falta})
    r = sembrar(s, repo=_RepoFalso(), actores=servicios)
    assert r.busquedas_sin_actor == [falta]
    assert r.busquedas_creadas == len(
        {(b.mecanismo, b.sitio, b.consulta) for b in s.busquedas if b.actor != falta}
    )


def test_la_busqueda_de_un_actor_retirado_queda_inactiva() -> None:
    s = _semillas()
    servicios, cat = _actores_falsos(set())
    repo = _RepoFalso()
    sembrar(s, repo=repo, actores=servicios)
    retirados = {a.id for a in cat.values() if not a.activo}
    assert retirados, "la semilla trae un actor retirado"
    assert all(activa is False for actor_id, activa in repo.busquedas.values() if actor_id in retirados)


def test_la_semilla_de_sectores_se_siembra_una_vez() -> None:
    """E9: grupos de población o actividad (R4), sembrados sin repetir; claves únicas y en minúsculas."""
    s = _semillas()
    claves = [x.clave for x in s.sectores]
    assert claves and len(set(claves)) == len(claves)
    assert all(c == c.lower() and " " not in c for c in claves)
    servicios, _ = _actores_falsos(set())
    repo = _RepoFalso()
    assert sembrar(s, repo=repo, actores=servicios).sectores_creados == len(claves)
    assert sembrar(s, repo=repo, actores=servicios).sectores_creados == 0
