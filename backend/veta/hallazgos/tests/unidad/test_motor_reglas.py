"""Las seis reglas deterministas del motor (E5, sesión 1). Sin base: datos mínimos sintéticos.

Cada regla tiene su caso que dispara y el que no debe disparar. Los valores esperados se calculan desde los
datos de la prueba, nunca se escriben a mano, y toda oración se comprueba contra sus valores.
"""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from veta.hallazgos.dominio.hallazgo import HallazgoPropuesto, numeros, numeros_sin_sustento
from veta.hallazgos.dominio.motor import (
    AfirmacionDiscurso,
    CifraDiscurso,
    Contendiente,
    Discurso,
    PropuestaDiscurso,
    TemaDiscurso,
    ValorMunicipal,
    cambios_fuertes,
    cifra,
    confianza_valor,
    extremos,
    reglas_discurso,
)

HOY = date(2026, 11, 5)


def _valor(n: int, valor: str, lugar: int, total: int = 5, **cambios: object) -> ValorMunicipal:
    datos: dict[str, object] = {
        "valor_id": 100 + n,
        "indicador_clave": "I-050.AGUA",
        "indicador": "Viviendas con agua entubada",
        "unidad": "porcentaje",
        "sentido": "mas_es_mejor",
        "cvegeo": f"3200{n}",
        "municipio": f"Municipio {n}",
        "periodo": "2025",
        "valor": Decimal(valor),
        "valor_estatal": Decimal("80.25"),
        "estatal_id": 99,
        "lugar": lugar,
        "total": total,
        "cv": Decimal("2"),
        "marcas": (),
        "fuente": "INEGI, Encuesta Intercensal 2025",
    }
    datos.update(cambios)
    return ValorMunicipal(**datos)  # type: ignore[arg-type]


VALORES = [
    _valor(1, "95.04", 1),
    _valor(2, "90", 2),
    _valor(3, "70.5", 3),
    _valor(4, "60.44", 4),
    _valor(5, "1234.56", 5),
]


def _sostenida(h: HallazgoPropuesto) -> None:
    assert numeros_sin_sustento(h.oracion, h.valores) == []
    assert h.evidencia, "toda regla deja al menos una evidencia"
    assert h.base_calculo


# --- formato y confianza de las cifras


@pytest.mark.parametrize(
    ("valor", "texto"),
    [
        ("95.04", "95.0"),
        ("90.00", "90"),
        ("1234.56", "1234.6"),  # norma del español: sin separador hasta cuatro cifras
        ("2014", "2014"),  # un año nunca lleva separador
        ("12500", "12,500"),
        ("0.042", "0.04"),
        ("-3.25", "-3.3"),
    ],
)
def test_cifra_redondea_y_separa_miles_desde_cinco_cifras(valor: str, texto: str) -> None:
    assert cifra(Decimal(valor)) == texto


@pytest.mark.parametrize(
    ("cv", "marcas", "esperada"),
    [
        (Decimal("2"), (), "alta"),
        (None, (), "alta"),
        (Decimal("15"), (), "media"),
        (Decimal("2"), ("cuestionado",), "media"),
        (Decimal("30"), (), None),
        (Decimal("2"), ("precision_baja",), None),
    ],
)
def test_confianza_de_un_valor(cv: Decimal | None, marcas: tuple[str, ...], esperada: str | None) -> None:
    assert confianza_valor(_valor(1, "1", 1, cv=cv, marcas=marcas)) == esperada


# --- extremo en el estado


def test_extremos_agrupa_los_primeros_y_los_ultimos_lugares_por_indicador() -> None:
    lugares = 2
    hallazgos = {h.clave_regla: h for h in extremos(VALORES, lugares=lugares, hoy=HOY, dias=180)}
    assert set(hallazgos) == {"extremo_estatal:I-050.AGUA:primeros", "extremo_estatal:I-050.AGUA:ultimos"}
    total = VALORES[0].total
    for lado, elegidos in (
        ("primeros", [v for v in VALORES if v.lugar <= lugares]),
        ("ultimos", [v for v in VALORES if v.lugar > total - lugares]),
    ):
        h = hallazgos[f"extremo_estatal:I-050.AGUA:{lado}"]
        _sostenida(h)
        assert h.tipo == "extremo_estatal" and h.regla == "extremo_estatal" and h.confianza == "alta"
        assert h.municipios == tuple(v.cvegeo for v in elegidos)
        assert {e.referencia_id for e in h.evidencia} == {v.valor_id for v in elegidos} | {99}
        assert {e.tipo for e in h.evidencia} == {"indicador_valor"}
        for v in elegidos:
            assert v.municipio in h.oracion and cifra(v.valor) in h.oracion
        assert cifra(VALORES[0].valor_estatal or Decimal(0)) in h.oracion
        assert h.caducidad == HOY + timedelta(days=180)
        assert "Viviendas con agua entubada" in h.evento_caducidad


def test_extremos_omite_los_valores_de_precision_baja_y_no_dispara_sin_ninguno() -> None:
    valores = [replace(v, marcas=("precision_baja",)) if v.lugar == 1 else v for v in VALORES]
    hallazgos = {h.clave_regla: h for h in extremos(valores, lugares=1, hoy=HOY, dias=180)}
    assert set(hallazgos) == {"extremo_estatal:I-050.AGUA:ultimos"}
    solo_baja = [replace(v, marcas=("precision_baja",)) for v in VALORES]
    assert extremos(solo_baja, lugares=1, hoy=HOY, dias=180) == []


def test_extremos_hereda_la_confianza_mas_baja_y_las_marcas() -> None:
    valores = [replace(v, marcas=("cuestionado",)) if v.lugar == 1 else v for v in VALORES]
    h = next(h for h in extremos(valores, lugares=2, hoy=HOY, dias=180) if h.clave_regla.endswith("primeros"))
    assert h.confianza == "media" and h.marcas == ("cuestionado",)


def test_extremos_dice_hacia_donde_van_los_lugares_segun_el_sentido() -> None:
    peor = [replace(v, sentido="mas_es_peor") for v in VALORES]
    neutro = [replace(v, sentido="neutro") for v in VALORES]
    h_peor = extremos(peor, lugares=1, hoy=HOY, dias=180)[0]
    h_neutro = extremos(neutro, lugares=1, hoy=HOY, dias=180)[0]
    assert "el primer lugar es el mejor" in h_peor.oracion
    assert "de mayor a menor" in h_neutro.oracion


def test_sin_valor_estatal_la_oracion_no_lo_inventa() -> None:
    valores = [replace(v, valor_estatal=None, estatal_id=None) for v in VALORES]
    for h in extremos(valores, lugares=1, hoy=HOY, dias=180):
        _sostenida(h)
        assert "estatal" not in h.oracion
        assert 99 not in {e.referencia_id for e in h.evidencia}


# --- cambio fuerte


def _con_anterior(v: ValorMunicipal, anterior: str) -> ValorMunicipal:
    return replace(
        v, anterior_id=v.valor_id + 1000, valor_anterior=Decimal(anterior), periodo_anterior="2020"
    )


def test_cambio_fuerte_marca_los_cambios_en_o_sobre_el_percentil() -> None:
    anteriores = ["94", "89", "50.5", "60", "1000"]
    valores = [_con_anterior(v, a) for v, a in zip(VALORES, anteriores, strict=True)]
    percentil = Decimal("60")
    cambios = sorted(abs(v.valor - (v.valor_anterior or Decimal(0))) for v in valores)
    rango = -(-len(cambios) * percentil // 100)  # rango más cercano (techo)
    umbral = cambios[int(rango) - 1]
    esperados = [v for v in valores if abs(v.valor - (v.valor_anterior or Decimal(0))) >= umbral]

    [h] = cambios_fuertes(valores, percentil=percentil, hoy=HOY, dias=180)
    _sostenida(h)
    assert h.clave_regla == "cambio_fuerte:I-050.AGUA" and h.tipo == "cambio_fuerte"
    assert set(h.municipios) == {v.cvegeo for v in esperados}
    ids = {e.referencia_id for e in h.evidencia}
    assert ids == {v.valor_id for v in esperados} | {v.anterior_id for v in esperados}
    for v in esperados:
        assert cifra(v.valor_anterior or Decimal(0)) in h.oracion and cifra(v.valor) in h.oracion


def test_sin_periodo_anterior_o_sin_cambio_no_hay_cambio_fuerte() -> None:
    assert cambios_fuertes(VALORES, percentil=Decimal("90"), hoy=HOY, dias=180) == []
    iguales = [_con_anterior(v, str(v.valor)) for v in VALORES]
    assert cambios_fuertes(iguales, percentil=Decimal("90"), hoy=HOY, dias=180) == []


# --- discurso

A = Contendiente(1, "Actor A", es_candidato=True)
B = Contendiente(2, "Actor B", es_candidato=False)
C = Contendiente(3, "Actor C", es_candidato=False)
AGUA = TemaDiscurso(10, "agua", "Agua", con_ambito=True)
CAMPO = TemaDiscurso(11, "campo", "Campo", con_ambito=True)
ESTILO = TemaDiscurso(12, "estilo_politico", "Estilo político", con_ambito=False)


def _af(
    n: int, actor: int, tema: int, doc: int, dias_atras: int = 10, **cambios: object
) -> AfirmacionDiscurso:
    datos: dict[str, object] = {
        "id": n,
        "clave": f"lote_001-{n:03d}",
        "actor_id": actor,
        "tema_id": tema,
        "documento_id": doc,
        "fecha": HOY - timedelta(days=dias_atras),
        "medio_propio": False,
        "verificada": False,
    }
    datos.update(cambios)
    return AfirmacionDiscurso(**datos)  # type: ignore[arg-type]


def _prop(n: int, actor: int, tema: int) -> PropuestaDiscurso:
    return PropuestaDiscurso(n, f"prop-{n}", actor, tema, HOY - timedelta(days=5), verificada=False)


def _cifra(n: int, actor: int, estado: str, valor: str, **cambios: object) -> CifraDiscurso:
    datos: dict[str, object] = {
        "id": n,
        "clave": f"cif-{n:03d}",
        "actor_id": actor,
        "indicador": "empleos_formales_perdidos",
        "valor": Decimal(valor),
        "valor_maximo": None,
        "unidad": "empleos",
        "valor_oficial": None,
        "fuente_oficial": None,
        "estado": estado,
        "fecha": HOY - timedelta(days=200),
        "verificada": False,
    }
    datos.update(cambios)
    return CifraDiscurso(**datos)  # type: ignore[arg-type]


AFIRMACIONES = (
    *(_af(n, A.actor_id, AGUA.id, doc=n) for n in range(1, 4)),  # A habla de agua; nadie más
    _af(4, A.actor_id, CAMPO.id, doc=4),
    _af(5, B.actor_id, CAMPO.id, doc=5, medio_propio=True),
    _af(6, B.actor_id, ESTILO.id, doc=6),
    _af(7, C.actor_id, AGUA.id, doc=7, dias_atras=400),  # fuera de la ventana
)
PROPUESTAS = (_prop(1, A.actor_id, CAMPO.id), _prop(2, B.actor_id, CAMPO.id))
CIFRAS = (
    _cifra(1, A.actor_id, "inconsistente_consigo_mismo", "1000"),
    _cifra(2, A.actor_id, "inconsistente_consigo_mismo", "2500"),
    _cifra(
        3,
        B.actor_id,
        "difiere",
        "40",
        indicador="homicidios",
        unidad="homicidios",
        valor_oficial=Decimal("55"),
        fuente_oficial="SESNSP 2025",
    ),
)
DISCURSO = Discurso((A, B, C), (AGUA, CAMPO, ESTILO), AFIRMACIONES, PROPUESTAS, CIFRAS)
VENTANA = HOY - timedelta(days=90)


def _correr(discurso: Discurso = DISCURSO, **cambios: object) -> dict[str, HallazgoPropuesto]:
    opciones: dict[str, object] = {
        "desde": VENTANA,
        "hoy": HOY,
        "minimo_afirmaciones": 3,
        "minimo_documentos": 2,
        "dias": 30,
    }
    opciones.update(cambios)
    return {h.clave_regla: h for h in reglas_discurso(discurso, **opciones)}  # type: ignore[arg-type]


def _en_ventana() -> list[AfirmacionDiscurso]:
    return [a for a in AFIRMACIONES if a.fecha >= VENTANA]


def test_tema_vacio_tema_con_ambito_del_que_se_habla_sin_propuestas() -> None:
    temas_con_propuesta = {p.tema_id for p in PROPUESTAS}
    esperados = {
        t.clave
        for t in (AGUA, CAMPO, ESTILO)
        if t.con_ambito and t.id not in temas_con_propuesta and any(a.tema_id == t.id for a in _en_ventana())
    }
    hallazgos = _correr()
    assert {k.split(":")[1] for k in hallazgos if k.startswith("tema_vacio:")} == esperados
    h = hallazgos["tema_vacio:agua"]
    _sostenida(h)
    assert h.tipo == "tema_vacio" and h.temas == (AGUA.id,)
    assert {e.referencia_id for e in h.evidencia} == {a.id for a in _en_ventana() if a.tema_id == AGUA.id}
    assert "fecha de publicación" in (h.base_calculo or "").lower()


def test_tema_exclusivo_un_solo_actor_con_el_minimo_de_afirmaciones() -> None:
    h = _correr()["tema_exclusivo:agua"]
    _sostenida(h)
    propias = [a for a in _en_ventana() if a.tema_id == AGUA.id]
    assert {a.actor_id for a in propias} == {A.actor_id}
    assert h.actores == (A.actor_id,) and A.nombre in h.oracion
    assert {e.referencia_id for e in h.evidencia} == {a.id for a in propias}
    # Con un mínimo mayor que sus afirmaciones, no dispara.
    assert "tema_exclusivo:agua" not in _correr(minimo_afirmaciones=len(propias) + 1)


def test_tema_disputado_candidato_y_algun_rival_con_propuesta() -> None:
    h = _correr()["tema_disputado:campo"]
    _sostenida(h)
    tres = replace(DISCURSO, propuestas=(*PROPUESTAS, _prop(3, C.actor_id, CAMPO.id)))
    h3 = _correr(tres)["tema_disputado:campo"]
    assert h3.oracion.startswith(f"{A.nombre}, {B.nombre} y {C.nombre} tienen")  # sin «y» repetida
    assert set(h.actores) == {p.actor_id for p in PROPUESTAS if p.tema_id == CAMPO.id}
    assert {e.tipo for e in h.evidencia} == {"propuesta"}
    sin_rival = replace(DISCURSO, propuestas=(PROPUESTAS[0],))
    assert "tema_disputado:campo" not in _correr(sin_rival)
    sin_candidato = replace(DISCURSO, contendientes=(replace(A, es_candidato=False), B, C))
    assert "tema_disputado:campo" not in _correr(sin_candidato)


def test_tema_disputado_pone_lado_a_lado_lo_que_propone_cada_uno_sin_meterlo_en_la_oracion() -> None:
    props = (
        replace(
            _prop(1, A.actor_id, CAMPO.id), descripcion="Agricultura por contrato", concrecion="propuesta"
        ),
        replace(_prop(2, B.actor_id, CAMPO.id), descripcion="Precio de garantía al frijol"),
    )
    h = _correr(replace(DISCURSO, propuestas=props))["tema_disputado:campo"]
    lados = h.datos["lado_a_lado"]
    assert [(x["nombre"], x["candidato"]) for x in lados] == [(A.nombre, True), (B.nombre, False)]
    assert [p["texto"] for x in lados for p in x["propuestas"]] == [
        "Agricultura por contrato",
        "Precio de garantía al frijol",
    ]
    assert "Agricultura" not in h.oracion and "frijol" not in h.oracion


def test_comparable_y_confianza_dependen_de_la_base_de_cada_actor() -> None:
    documentos = {
        c.actor_id: len({a.documento_id for a in _en_ventana() if a.actor_id == c.actor_id})
        for c in (A, B, C)
    }
    minimo = max(documentos.values())
    h = _correr(minimo_documentos=minimo)["tema_exclusivo:agua"]
    assert h.comparable is all(n >= minimo for n in documentos.values())
    assert h.comparable is False and h.confianza == "baja"
    todos = replace(DISCURSO, contendientes=(A, B))
    alcanza = min(documentos[A.actor_id], documentos[B.actor_id])
    h2 = _correr(todos, minimo_documentos=alcanza)["tema_exclusivo:agua"]
    assert h2.comparable is True and h2.confianza == "media"
    verificado = replace(todos, afirmaciones=tuple(replace(a, verificada=True) for a in AFIRMACIONES))
    assert _correr(verificado, minimo_documentos=alcanza)["tema_exclusivo:agua"].confianza == "alta"


def test_inconsistencia_agrupa_por_actor_e_indicador_y_cita_la_fecha_de_publicacion() -> None:
    hallazgos = _correr()
    claves = {k for k in hallazgos if k.startswith("inconsistencia:")}
    grupos = {(c.actor_id, c.indicador) for c in CIFRAS}
    assert claves == {f"inconsistencia:{a}:{i}" for a, i in grupos}
    h = hallazgos[f"inconsistencia:{A.actor_id}:empleos_formales_perdidos"]
    _sostenida(h)
    assert h.comparable is None and h.tipo == "inconsistencia"
    for c in CIFRAS[:2]:
        assert cifra(c.valor) in h.oracion and c.fecha.isoformat() in h.oracion
    assert "publicad" in h.oracion
    h_b = hallazgos[f"inconsistencia:{B.actor_id}:homicidios"]
    _sostenida(h_b)
    assert cifra(Decimal("55")) in h_b.oracion and "SESNSP 2025" in h_b.oracion


def _con_cifras(*cifras: CifraDiscurso) -> dict[str, HallazgoPropuesto]:
    return {
        k: h for k, h in _correr(replace(DISCURSO, cifras=cifras)).items() if k.startswith(("inc", "cam"))
    }


def test_cifras_distintas_del_mismo_periodo_son_inconsistencia() -> None:
    hallazgos = _con_cifras(
        _cifra(1, A.actor_id, "inconsistente_consigo_mismo", "6000", periodo="2026"),
        _cifra(2, A.actor_id, "inconsistente_consigo_mismo", "7000", periodo="2026 "),
    )
    assert set(hallazgos) == {f"inconsistencia:{A.actor_id}:empleos_formales_perdidos"}
    h = next(iter(hallazgos.values()))
    _sostenida(h)
    assert "mismo periodo" in h.oracion and h.datos["consigo_mismo"] is True


def test_cifras_de_periodos_distintos_son_una_cifra_que_cambio_con_el_tiempo() -> None:
    hallazgos = _con_cifras(
        _cifra(1, A.actor_id, "inconsistente_consigo_mismo", "40000", periodo="a feb 2026"),
        _cifra(2, A.actor_id, "inconsistente_consigo_mismo", "35000", periodo="a oct 2026"),
    )
    assert set(hallazgos) == {f"cambio_de_cifra:{A.actor_id}:empleos_formales_perdidos"}
    h = next(iter(hallazgos.values()))
    _sostenida(h)
    assert h.tipo == "cambio_de_cifra" and "cambió con el tiempo" in h.oracion
    assert "a feb 2026" in h.oracion and "a oct 2026" in h.oracion
    assert [c["periodo"] for c in h.datos["cifras"]] == ["a feb 2026", "a oct 2026"]


def test_varios_periodos_con_un_choque_dentro_de_uno_dan_los_dos_hallazgos() -> None:
    # 130 en 2022-2023, 36 en 2024 y, para 2026, 3 y 4: cambió con el tiempo y en 2026 no coincide
    hallazgos = _con_cifras(
        _cifra(
            1, B.actor_id, "inconsistente_consigo_mismo", "130", indicador="homicidios", periodo="2022-2023"
        ),
        _cifra(2, B.actor_id, "inconsistente_consigo_mismo", "36", indicador="homicidios", periodo="2024"),
        _cifra(
            3, B.actor_id, "inconsistente_consigo_mismo", "3", indicador="homicidios", periodo="2026 (a oct)"
        ),
        _cifra(
            4, B.actor_id, "inconsistente_consigo_mismo", "4", indicador="homicidios", periodo="2026 (a oct)"
        ),
    )
    inconsistencia = hallazgos[f"inconsistencia:{B.actor_id}:homicidios"]
    cambio = hallazgos[f"cambio_de_cifra:{B.actor_id}:homicidios"]
    assert [e.clave for e in inconsistencia.evidencia] == ["cif-003", "cif-004"]
    assert len(cambio.evidencia) == 4
    _sostenida(inconsistencia)
    _sostenida(cambio)


def test_una_cifra_que_difiere_de_la_oficial_sigue_siendo_inconsistencia_sin_importar_el_periodo() -> None:
    hallazgos = _con_cifras(
        _cifra(1, A.actor_id, "difiere", "27", periodo="actual", valor_oficial=Decimal("12.9")),
    )
    assert set(hallazgos) == {f"inconsistencia:{A.actor_id}:empleos_formales_perdidos"}


def test_solo_cuentan_los_contendientes_de_la_campana() -> None:
    sin_c = replace(DISCURSO, contendientes=(A, B))
    hallazgos = _correr(sin_c)
    assert all(C.actor_id not in h.actores for h in hallazgos.values())


def test_las_oraciones_del_discurso_no_llevan_conteos() -> None:
    for h in _correr().values():
        if h.tipo not in ("inconsistencia", "cambio_de_cifra"):
            assert numeros(h.oracion) == [], h.oracion
