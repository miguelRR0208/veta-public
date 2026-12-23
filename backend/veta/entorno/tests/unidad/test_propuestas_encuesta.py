"""E8, sesión 6: propuestas de números para la captura de encuestas (dominio puro).

Los esperados salen de los mismos datos con que se arma cada texto o tabla de prueba (nada a mano).
"""

from decimal import Decimal

import pytest

from veta.entorno.dominio import propuestas_encuesta as p
from veta.entorno.dominio.semillas import SemillaInvalida

ACTORES = [
    p.ActorConocido("cand_a", "Ana «La Güera» Pérez", "contendiente", (r"\bguera\b",)),
    p.ActorConocido("cand_b", "Beto Ruiz", "contendiente"),
    p.ActorConocido("rojo", "Partido Rojo", "partido_coalicion"),
    p.ActorConocido("azul", "Azul", "partido_coalicion"),
    p.ActorConocido("no_sabe", "No sabe", "opcion"),
    p.ActorConocido("gob", "Gobernadora Luz", "referente"),
]

SEMILLA = [
    {"tipo": "alias", "clave": "cand_b", "frases": "ruiz"},
    {"tipo": "alias", "clave": "no_sabe", "frases": "aun no decide;indecisos"},
    {"tipo": "alias", "clave": "fantasma", "frases": "nadie"},  # actor que ya no está: se ignora
    {"tipo": "metrica", "clave": "conocimiento", "alcance": "cerca", "frases": "de conocimiento"},
    {"tipo": "metrica", "clave": "opinion_buena", "alcance": "cerca", "frases": "opinion buena"},
    {"tipo": "metrica", "clave": "desaprobacion", "alcance": "cerca", "frases": "desaprobacion"},
    {"tipo": "metrica", "clave": "aprobacion", "alcance": "cerca", "frases": "aprobacion"},
    {"tipo": "metrica", "clave": "disposicion_voto_si", "alcance": "cerca", "frases": "si votaria"},
    {
        "tipo": "metrica",
        "clave": "rechazo_partido",
        "alcance": "parrafo",
        "actores": "partido_coalicion",
        "frases": "nunca votaria",
    },
    {"tipo": "exclusion", "clave": "-", "frases": "margen de error;diferencia;ventaja;puntos mas"},
    {"tipo": "defecto", "clave": "intencion_bruta", "actores": "contendiente"},
    {"tipo": "defecto", "clave": "preferencia_partido", "actores": "partido_coalicion"},
]


@pytest.fixture(scope="module")
def reglas() -> p.Reglas:
    return p.leer_reglas(SEMILLA, ACTORES)


def _filas(propuestas: list[p.Propuesta]) -> list[tuple[str | None, str | None, Decimal]]:
    return [(x.actor, x.metrica, x.valor) for x in propuestas]


def _nota(*parrafos: str) -> list[p.FragmentoTexto]:
    return [p.FragmentoTexto(f"§{i}", t) for i, t in enumerate(parrafos, start=1)]


def _todas_en_fuente(propuestas: list[p.Propuesta]) -> None:
    assert propuestas and all(p.valor_en_fuente(x) for x in propuestas)


def test_el_texto_plano_conserva_las_posiciones() -> None:
    texto = "Marisa Ortega «Nora», 28.6 %; PEÑA"
    plano = p.plano_mismo_largo(texto)
    assert len(plano) == len(texto) and plano.startswith("marisa ortega")


def test_partidos_separados_por_punto_y_coma(reglas: p.Reglas) -> None:
    datos = {"rojo": Decimal("33"), "azul": Decimal("13")}
    texto = "; ".join(f"{n} {v}%" for n, v in zip(("Partido Rojo", "Azul"), datos.values(), strict=True))
    salida = p.del_texto(_nota(texto), reglas)
    assert _filas(salida) == [(a, "preferencia_partido", v) for a, v in datos.items()]
    _todas_en_fuente(salida)


def test_la_persona_gana_al_partido_y_cuentan_los_numeros_sueltos_tras_con(reglas: p.Reglas) -> None:
    a, b = Decimal("28.6"), Decimal("19.3")
    texto = f"Ana Pérez, del Partido Rojo, alcanza {a} por ciento; le sigue Beto Ruiz, de Azul, con {b}."
    assert _filas(p.del_texto(_nota(texto), reglas)) == [
        ("cand_a", "intencion_bruta", a),
        ("cand_b", "intencion_bruta", b),
    ]


def test_el_actor_se_hereda_en_la_oracion_y_la_metrica_sale_de_lo_que_sigue(reglas: p.Reglas) -> None:
    c, o = Decimal("28"), Decimal("62")
    texto = f"La Güera tiene un {c} por ciento de conocimiento, y {o} por ciento de opinión buena."
    assert _filas(p.del_texto(_nota(texto), reglas)) == [
        ("cand_a", "conocimiento", c),
        ("cand_a", "opinion_buena", o),
    ]


def test_aprobacion_y_desaprobacion_no_se_confunden(reglas: p.Reglas) -> None:
    texto = "Gobernadora Luz registra 57.3 por ciento de desaprobación y 28.3 por ciento de aprobación."
    assert [(x.actor, x.metrica) for x in p.del_texto(_nota(texto), reglas)] == [
        ("gob", "desaprobacion"),
        ("gob", "aprobacion"),
    ]


def test_margen_diferencia_y_ventaja_no_son_resultados(reglas: p.Reglas) -> None:
    texto = (
        "Ana Pérez obtiene 30%. La diferencia con Beto Ruiz es de 9.3 puntos y su ventaja, de 4 puntos. "
        "El margen de error es de ±3.1 puntos; Beto Ruiz queda siete puntos más abajo."
    )
    assert _filas(p.del_texto(_nota(texto), reglas)) == [("cand_a", "intencion_bruta", Decimal("30"))]


def test_numeros_con_letra_fechas_y_cantidades(reglas: p.Reglas) -> None:
    texto = "Del 17 al 20 de septiembre, con mil 20 entrevistas: Beto Ruiz, con nueve por ciento."
    assert _filas(p.del_texto(_nota(texto), reglas)) == [("cand_b", "intencion_bruta", Decimal(9))]


def test_sin_actor_no_se_propone_fuera_de_una_lista(reglas: p.Reglas) -> None:
    assert p.del_texto(_nota("En otro estado, alguien registra 76.3 por ciento."), reglas) == []


def test_metrica_de_parrafo_solo_para_los_tipos_que_dice(reglas: p.Reglas) -> None:
    texto = "Rojo es el partido por el que más gente nunca votaría: Partido Rojo, con 29 %; Azul, con 26 %."
    salida = p.del_texto(_nota(texto), reglas)
    assert {(x.actor, x.metrica) for x in salida} == {
        ("rojo", "rechazo_partido"),
        ("azul", "rechazo_partido"),
    }


def test_la_lista_toma_contexto_del_encabezado_y_deja_sin_actor_lo_desconocido(reglas: p.Reglas) -> None:
    si, otro, ns = Decimal("43.2"), Decimal("16.7"), Decimal("6.5")
    salida = p.del_texto(
        _nota(
            "¿Votaría usted por Ana Pérez?",
            f"- Sí votaría: {si}%",
            f"- Persona Equis: {otro}%",
            f"- Aún no decide: {ns}%",
        ),
        reglas,
    )
    assert _filas(salida) == [
        ("cand_a", "disposicion_voto_si", si),
        (None, None, otro),
        ("no_sabe", None, ns),
    ]
    assert salida[1].etiqueta == "Persona Equis" and {x.bloque for x in salida} == {"§1"}
    _todas_en_fuente(salida)


def test_el_titular_que_repite_un_parrafo_da_una_sola_propuesta(reglas: p.Reglas) -> None:
    texto = "Azul 41.5%"
    salida = p.del_texto([p.FragmentoTexto("titular", texto), p.FragmentoTexto("§1", texto)], reglas)
    assert len(salida) == 1 and salida[0].referencia == "titular"


def _tabla(filas: list[list[str]], pagina: int = 3) -> p.TablaPdf:
    return p.TablaPdf(pagina, 1, tuple(tuple(f) for f in filas))


def test_tabla_con_actores_en_la_primera_columna(reglas: p.Reglas) -> None:
    filas = [
        ["Candidatura", "Intención", "Opinión buena"],
        ["Ana Pérez", "35.0", "50"],
        ["Beto Ruiz", "20,5%", "x"],
    ]
    salida = p.de_tablas([_tabla(filas)], reglas)
    esperado = [
        ("cand_a", "intencion_bruta", Decimal("35.0")),
        ("cand_a", "opinion_buena", Decimal("50")),
        ("cand_b", "intencion_bruta", Decimal("20.5")),
    ]
    assert _filas(salida) == esperado
    assert salida[0].referencia == "p. 3, tabla 1, fila 2" and salida[0].encabezado == "Intención"
    _todas_en_fuente(salida)


def test_tabla_traspuesta_cuando_los_actores_van_en_el_encabezado(reglas: p.Reglas) -> None:
    filas = [["Escenario", "Ana Pérez", "Beto Ruiz"], ["Con alianza", "31", "29"]]
    salida = p.de_tablas([_tabla(filas)], reglas)
    assert [(x.actor, x.valor, x.encabezado) for x in salida] == [
        ("cand_a", Decimal(31), "Con alianza"),
        ("cand_b", Decimal(29), "Con alianza"),
    ]


def test_la_ia_queda_marcada() -> None:
    base = p.Propuesta("texto", "§1", Decimal(1), "a", "A", None, "A 1%", "§1")
    assert [(x.origen, x.modelo) for x in p.marcar_ia([base], "modelo-x")] == [("ia", "modelo-x")]


def test_medir_cuenta_aciertos_por_valor_y_por_metrica(reglas: p.Reglas) -> None:
    datos = [("cand_a", "intencion_bruta", Decimal("33.1")), ("cand_b", "intencion_bruta", Decimal("17.9"))]
    texto = f"Ana Pérez obtiene {datos[0][2]}%; Beto Ruiz, {datos[1][2]}%. Indecisos 12.4%."
    propuestas = p.del_texto(_nota(texto), reglas)
    resultados = [p.ResultadoConocido(*d) for d in datos]
    # Uno con otra métrica (se acierta el valor, no la métrica) y uno que no está en el texto.
    resultados += [
        p.ResultadoConocido("no_sabe", "otra", Decimal("12.4")),
        p.ResultadoConocido("rojo", "x", Decimal(5)),
    ]
    m = p.medir(propuestas, resultados, texto)
    assert (m.resultados, m.en_fuente) == (len(resultados), len(resultados) - 1)
    assert (m.aciertos_valor, m.aciertos_metrica) == (len(datos) + 1, len(datos))
    assert (m.propuestas, m.propuestas_acertadas) == (len(propuestas), len(datos) + 1)
    assert [r.actor for r in m.faltantes] == ["rojo"]
    total = m + m
    assert total.resultados == 2 * m.resultados and total.cobertura_valor == m.cobertura_valor


@pytest.mark.parametrize(
    ("fila", "mensaje"),
    [
        ({"tipo": "otro", "clave": "x"}, "desconocido"),
        ({"tipo": "metrica", "clave": "x", "alcance": "lejos", "frases": "y"}, "alcance"),
        ({"tipo": "parametro", "clave": "ventana_despues", "frases": "mucho"}, "sin número"),
        ({"tipo": "exclusion", "clave": "-", "frases": ""}, "sin frases"),
    ],
)
def test_la_semilla_invalida_se_rechaza_con_su_fila(fila: dict[str, str], mensaje: str) -> None:
    with pytest.raises(SemillaInvalida, match=mensaje):
        p.leer_reglas([fila], ACTORES)


def test_parametros_de_la_semilla() -> None:
    r = p.leer_reglas([{"tipo": "parametro", "clave": "max_valor", "frases": "50"}], ACTORES)
    assert r.max_valor == 50
    assert p.del_texto(_nota("Azul 60%"), r) == []


def test_piso_de_la_medicion() -> None:
    piso = p.leer_piso(
        [
            {"parametro": "cobertura_valor_min", "valor": "0.5"},
            {"parametro": "cobertura_metrica_min", "valor": "0.4"},
            {"parametro": "precision_min", "valor": "0.3"},
        ]
    )
    m = p.Medicion(resultados=10, aciertos_valor=5, aciertos_metrica=3, propuestas=10, propuestas_acertadas=5)
    assert p.bajo_el_piso(m, piso) == ["cobertura con métrica: 0.300 < 0.4"]
    with pytest.raises(SemillaInvalida):
        p.leer_piso([{"parametro": "precision_min", "valor": "2"}])
