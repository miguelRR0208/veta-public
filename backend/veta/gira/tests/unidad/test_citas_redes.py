"""Unidad: «Lo que se comenta» en redes (citas por grupo o página), con datos sintéticos (nada real).

Solo citas verificadas contra su párrafo y con texto; las fuentes son grupos o páginas (del título de la
publicación, con sus miembros o seguidores si los trae); filtros de municipio, tema y periodo; orden de la
más reciente a la más antigua y paginación por cursor.
"""

from datetime import date

import pytest

from veta.gira.dominio.citas_redes import (
    citas_redes,
    clave_cita,
    fuentes_redes,
    opciones_citas,
    tamano_de_titulo,
)
from veta.gira.dominio.problemas import PercepcionLeida, SenalDetalle

HOY = date(2026, 12, 3)
GRUPO = "Publicación en el grupo «Vecinos de Fresnillo» (13,000 miembros)"
GRUPO_NUEVO = "Publicación en el grupo «Vecinos de Fresnillo» (13,500 miembros)"
PAGINA = "Publicación en la página «Noticias Zac» (380,000 seguidores)"
SIN_CIFRA = "Publicación en el grupo «Mercado de Jerez» (miembros no precisados)"
SIN_ORIGEN = "Publicación en Facebook (grupo o página no identificado por el bot)"


def _s(
    i: int,
    titulo: str = GRUPO,
    fecha: date = date(2026, 11, 20),
    cvegeo: str = "32010",
    tema: str = "agua",
    cita: str | None = "No hay agua desde el lunes",
    verificada: bool = True,
    tipo_doc: str = "redes",
    documento: int | None = None,
    formulada_por: str = "ciudadania",
    tipo: str = "queja",
) -> SenalDetalle:
    return SenalDetalle(
        id=i,
        cvegeo=cvegeo,
        tema=tema,
        asunto="  falta de   agua ",
        tipo=tipo,
        formulada_por=formulada_por,
        documento_id=documento if documento is not None else i,
        fecha=fecha,
        documento_tipo=tipo_doc,
        documento_titulo=titulo,
        medio_clave="facebook",
        medio_nombre="Facebook",
        cita=cita,
        cita_verificada=verificada,
    )


def _p(
    i: int,
    titulo: str = PAGINA,
    fecha: date = date(2026, 11, 21),
    cvegeo: str | None = None,
    tono: str = "desfavorable",
    cita: str | None = "El gobierno no hace nada",
    verificada: bool = True,
    documento: int | None = None,
) -> PercepcionLeida:
    return PercepcionLeida(
        id=i,
        cvegeo=cvegeo,
        sobre="gobierno_estatal",
        sobre_nombre="Gobierno del estado",
        sobre_tipo="gobierno",
        tono=tono,
        quien="ciudadania",
        tema="seguridad",
        asunto="hartazgo con la policía",
        documento_id=documento if documento is not None else 1000 + i,
        fecha=fecha,
        documento_tipo="redes",
        documento_titulo=titulo,
        medio_clave="facebook",
        medio_nombre="Facebook",
        cita=cita,
        cita_verificada=verificada,
    )


# ------------------------------------------------------------------------------------------------ tamaño


@pytest.mark.parametrize(
    ("titulo", "esperado"),
    [
        (GRUPO, (13000, "miembros")),
        (PAGINA, (380000, "seguidores")),
        ("Publicación en el grupo «X» (1 200 miembros)", (1200, "miembros")),
        ("Publicación en el grupo «X» (90 Miembros)", (90, "miembros")),
        (SIN_CIFRA, None),
        (SIN_ORIGEN, None),
        ("", None),
    ],
)
def test_miembros_o_seguidores_del_titulo(titulo: str, esperado: tuple[int, str] | None) -> None:
    assert tamano_de_titulo(titulo) == esperado


# ------------------------------------------------------------------------------------------------ fuentes


def test_las_fuentes_se_agrupan_por_grupo_o_pagina_y_van_por_publicaciones() -> None:
    senales = [
        _s(1, documento=1),
        _s(2, documento=1),  # misma publicación
        _s(3, documento=2, fecha=date(2026, 11, 25), titulo=GRUPO_NUEVO, cvegeo="32017"),
        _s(4, documento=3, titulo=SIN_CIFRA, cvegeo="32020"),
        _s(5, documento=4, cita=None),  # cuenta como publicación de la fuente, no como cita
        _s(6, documento=9, tipo_doc="prensa", titulo="Nota"),  # no es de redes
    ]
    fuentes = fuentes_redes(senales, [_p(1, documento=50), _p(2, documento=51, cita="   ")])
    assert [f.clave for f in fuentes] == [
        "grupo:vecinos de fresnillo",
        "página:noticias zac",
        "grupo:mercado de jerez",
    ]
    vecinos, noticias, mercado = fuentes
    assert (vecinos.clase, vecinos.nombre) == ("grupo", "Vecinos de Fresnillo")
    assert (vecinos.publicaciones, vecinos.senales, vecinos.percepciones, vecinos.citas) == (3, 4, 0, 3)
    # La cifra es la de la publicación más reciente que la trae.
    assert (vecinos.tamano, vecinos.unidad) == (13500, "miembros")
    assert vecinos.municipios == ("32010", "32017")
    assert (noticias.clase, noticias.tamano, noticias.unidad) == ("página", 380000, "seguidores")
    assert (noticias.publicaciones, noticias.percepciones, noticias.citas) == (2, 2, 1)
    assert noticias.municipios == ()  # estatal
    assert (mercado.tamano, mercado.unidad) == (None, None)


def test_una_fuente_sin_citas_verificadas_no_se_lista() -> None:
    fuentes = fuentes_redes([_s(1, verificada=False), _s(2, titulo=PAGINA, cita="")], [])
    assert fuentes == ()


def test_la_publicacion_sin_grupo_identificado_es_facebook() -> None:
    (f,) = fuentes_redes([_s(1, titulo=SIN_ORIGEN)], [])
    assert (f.clave, f.clase, f.nombre) == ("medio:facebook", None, "Facebook")


# ------------------------------------------------------------------------------------------------ citas


def test_solo_citas_verificadas_con_texto_de_redes() -> None:
    senales = [
        _s(1),
        _s(2, verificada=False),
        _s(3, cita="  "),
        _s(4, cita=None),
        _s(5, tipo_doc="prensa", titulo="Nota"),
    ]
    r = citas_redes(senales, [_p(1), _p(2, verificada=False)], hoy=HOY)
    assert [c.id for c in r.citas] == ["p-1", "s-1"]
    assert r.total == 2 and r.siguiente is None


def test_la_cita_dice_su_clase_tono_y_de_quien_se_habla_sin_notas_ni_ligas() -> None:
    r = citas_redes([_s(1, tipo="peticion")], [_p(1, tono="mixto")], hoy=HOY)
    percepcion, senal = r.citas
    assert (percepcion.clase, percepcion.tono, percepcion.sobre) == (
        "percepcion",
        "mixto",
        "Gobierno del estado",
    )
    assert percepcion.fuente == "página:noticias zac" and percepcion.fuente_nombre == "Noticias Zac"
    assert percepcion.fuente_clase == "página" and percepcion.cvegeo is None
    assert (senal.clase, senal.tono, senal.sobre) == ("peticion", None, None)
    assert senal.asunto == "falta de agua" and senal.tema == "agua" and senal.cvegeo == "32010"
    assert senal.texto == "No hay agua desde el lunes"
    assert not hasattr(senal, "notas") and not hasattr(senal, "url")


def test_filtra_por_fuente_municipio_tema_y_periodo() -> None:
    senales = [
        _s(1, cvegeo="32010", tema="agua"),
        _s(2, cvegeo="32017", tema="agua"),
        _s(3, cvegeo="32010", tema="seguridad"),
        _s(4, titulo=PAGINA, cvegeo="32010", tema="agua"),
        _s(5, fecha=date(2026, 1, 5)),
        _s(6, fecha=date(2026, 12, 4)),  # después de hoy
    ]
    ids = lambda **kw: [c.id for c in citas_redes(senales, [_p(1)], hoy=HOY, **kw).citas]  # noqa: E731
    assert ids(fuente="página:noticias zac") == ["p-1", "s-4"]
    assert ids(fuente="grupo:vecinos de fresnillo", municipio="32010") == ["s-3", "s-1", "s-5"]
    assert ids(municipio="32010", tema="agua") == ["s-4", "s-1", "s-5"]
    assert ids(tema="seguridad") == ["p-1", "s-3"]  # la percepción estatal no entra con un municipio
    assert "p-1" not in ids(municipio="32010")
    assert ids(desde=date(2026, 6, 1), municipio="32010", tema="agua") == ["s-4", "s-1"]
    assert "s-6" not in ids()


def test_orden_de_la_mas_reciente_y_paginacion_por_cursor() -> None:
    senales = [_s(i, fecha=date(2026, 11, 1 + i % 5)) for i in range(1, 24)]
    percepciones = [_p(i, fecha=date(2026, 11, 3)) for i in range(1, 4)]
    todas = citas_redes(senales, percepciones, hoy=HOY, limite=100).citas
    llaves = [(c.fecha, c.id) for c in todas]
    assert [c.fecha for c in todas] == sorted((c.fecha for c in todas), reverse=True)
    assert len(todas) == 26
    # Mismo día: id descendente (señal antes que percepción con el mismo id).
    mismo_dia = [c.id for c in todas if c.fecha == date(2026, 11, 3)]
    assert mismo_dia == ["s-22", "s-17", "s-12", "s-7", "p-3", "s-2", "p-2", "p-1"]

    primera = citas_redes(senales, percepciones, hoy=HOY, limite=10)
    assert len(primera.citas) == 10 and primera.total == 26
    assert primera.siguiente == clave_cita(primera.citas[-1])
    segunda = citas_redes(senales, percepciones, hoy=HOY, limite=10, despues_de=primera.siguiente)
    tercera = citas_redes(senales, percepciones, hoy=HOY, limite=10, despues_de=segunda.siguiente)
    assert tercera.siguiente is None and len(tercera.citas) == 6
    juntas = [(c.fecha, c.id) for p in (primera, segunda, tercera) for c in p.citas]
    assert juntas == llaves
    assert segunda.total == 26  # el total no cambia al paginar


def test_el_cursor_invalido_es_un_error_y_el_limite_se_acota() -> None:
    with pytest.raises(ValueError, match="cursor"):
        citas_redes([_s(1)], [], hoy=HOY, despues_de="mañana")
    with pytest.raises(ValueError, match="cursor"):
        citas_redes([_s(1)], [], hoy=HOY, despues_de="2026-11-20:x-1")
    assert len(citas_redes([_s(i) for i in range(1, 5)], [], hoy=HOY, limite=0).citas) == 1
    assert len(citas_redes([_s(i) for i in range(1, 300)], [], hoy=HOY, limite=1000).citas) == 100


def test_las_opciones_de_filtro_son_las_de_las_citas_del_periodo() -> None:
    senales = [
        _s(1, cvegeo="32017", tema="agua"),
        _s(2, cvegeo="32010", tema="campo"),
        _s(3, cvegeo="32020", tema="salud", verificada=False),
        _s(4, cvegeo="32030", tema="obra", fecha=date(2025, 1, 1)),
    ]
    municipios, temas = opciones_citas(senales, [_p(1)], desde=date(2026, 1, 1), hoy=HOY)
    assert municipios == ("32010", "32017")
    assert temas == ("agua", "campo", "seguridad")
