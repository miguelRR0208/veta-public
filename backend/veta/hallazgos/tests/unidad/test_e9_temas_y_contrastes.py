"""Temas con «por consolidar», temas excluidos, contraste de concreción y bandeja de posibles contrastes (E9,
sesión 3). Datos sintéticos; lo esperado se calcula desde los datos de la prueba."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from veta.hallazgos.dominio.contrastes import ContrasteInvalido, Lado, confirmar, posibles
from veta.hallazgos.dominio.hallazgo import HallazgoPropuesto, numeros_sin_sustento
from veta.hallazgos.dominio.motor import (
    TEMA_SIN_CLASIFICAR,
    AfirmacionDiscurso,
    Contendiente,
    Discurso,
    PropuestaDiscurso,
    TemaDiscurso,
    reglas_discurso,
)

HOY = date(2026, 11, 11)
DESDE = HOY - timedelta(days=90)
A = Contendiente(1, "Actor A", es_candidato=True)
B = Contendiente(2, "Actor B", es_candidato=False)
AGUA = TemaDiscurso(10, "agua", "Agua", con_ambito=True)
CAMPO = TemaDiscurso(11, "campo", "Campo", con_ambito=True)
CONCRECIONES = {"idea_general": (1, "Idea general"), "propuesta": (2, "Propuesta"),
                "compromiso_cifra_fecha": (3, "Compromiso con cifra y fecha")}  # fmt: skip


def _af(n: int, actor: int, tema: int, tipo: str = "diagnostico", concrecion: str = "idea_general",
        **cambios: object) -> AfirmacionDiscurso:  # fmt: skip
    datos: dict[str, object] = {
        "id": n, "clave": f"lote_001-{n:03d}", "actor_id": actor, "tema_id": tema, "documento_id": n,
        "fecha": HOY - timedelta(days=10), "medio_propio": False, "verificada": False, "tipo": tipo,
        "concrecion": concrecion,
    }  # fmt: skip
    datos.update(cambios)
    return AfirmacionDiscurso(**datos)  # type: ignore[arg-type]


def _prop(
    n: int, actor: int, tema: int, concrecion: str, dias_atras: int = 5, **cambios: object
) -> PropuestaDiscurso:
    datos: dict[str, object] = {
        "id": n, "clave": f"prop-{n}", "actor_id": actor, "tema_id": tema,
        "fecha": HOY - timedelta(days=dias_atras), "verificada": False, "concrecion": concrecion,
    }  # fmt: skip
    datos.update(cambios)
    return PropuestaDiscurso(**datos)  # type: ignore[arg-type]


def _correr(d: Discurso, **cambios: object) -> dict[str, HallazgoPropuesto]:
    opciones: dict[str, object] = {
        "desde": DESDE, "hoy": HOY, "minimo_afirmaciones": 1, "minimo_documentos": 1, "dias": 30,
        "concreciones": CONCRECIONES,
    }  # fmt: skip
    opciones.update(cambios)
    return {h.clave_regla: h for h in reglas_discurso(d, **opciones)}  # type: ignore[arg-type]


def test_una_afirmacion_por_consolidar_cuenta_como_propuesta() -> None:
    suelta = _af(2, B.actor_id, AGUA.id, tipo="propuesta")
    d = Discurso(
        (A, B),
        (AGUA,),
        (_af(1, A.actor_id, AGUA.id), suelta),
        (_prop(1, A.actor_id, AGUA.id, "propuesta"),),
        (),
    )
    hs = _correr(d)
    assert "tema_vacio:agua" not in hs
    h = hs["tema_disputado:agua"]
    assert ("afirmacion", suelta.clave) in {(e.tipo, e.clave) for e in h.evidencia}
    assert "por consolidar" in (h.base_calculo or "")
    # Ya ligada a una propuesta, la afirmación sola no cuenta: el tema deja de estar disputado.
    ligada = replace(d, afirmaciones=(d.afirmaciones[0], replace(suelta, ligada=True)))
    assert "tema_disputado:agua" not in _correr(ligada)


def test_un_tema_excluido_no_es_tema_vacio() -> None:
    d = Discurso((A, B), (AGUA,), (_af(1, A.actor_id, AGUA.id),), (), ())
    assert "tema_vacio:agua" in _correr(d)
    assert "tema_vacio:agua" not in _correr(d, excluidos_vacio=(AGUA.clave,))


def test_una_propuesta_cuenta_si_sus_afirmaciones_se_traslapan_con_la_ventana() -> None:
    larga = _prop(1, A.actor_id, AGUA.id, "propuesta", dias_atras=5, primera=DESDE - timedelta(days=300))
    vieja = _prop(2, B.actor_id, AGUA.id, "propuesta", dias_atras=200)
    assert larga.en_ventana(DESDE, HOY) and not vieja.en_ventana(DESDE, HOY)
    d = Discurso((A, B), (AGUA,), (_af(1, A.actor_id, AGUA.id),), (larga, vieja), ())
    assert "tema_disputado:agua" not in _correr(d)  # la de B quedó fuera
    assert "tema_vacio:agua" not in _correr(d)  # la de A sí cuenta


def test_contraste_de_concrecion_entre_el_nivel_mas_alto_y_el_mas_bajo() -> None:
    alto = max(CONCRECIONES, key=lambda k: CONCRECIONES[k][0])
    bajo = min(CONCRECIONES, key=lambda k: CONCRECIONES[k][0])
    medio = next(k for k in CONCRECIONES if k not in (alto, bajo))
    props = (_prop(1, A.actor_id, CAMPO.id, bajo), _prop(2, B.actor_id, CAMPO.id, alto))
    d = Discurso((A, B), (CAMPO,), (), props, ())
    h = _correr(d)[f"contraste_concrecion:campo:{B.actor_id}"]
    assert h.tipo == "contraste" and set(h.actores) == {A.actor_id, B.actor_id}
    assert h.oracion.index(B.nombre) < h.oracion.index(A.nombre)  # el concreto va primero
    assert CONCRECIONES[alto][1] in h.oracion and numeros_sin_sustento(h.oracion, h.valores) == []
    # Con un nivel intermedio de un lado no hay contraste; sin catálogo, tampoco.
    intermedio = replace(d, propuestas=(props[0], replace(props[1], concrecion=medio)))
    assert not any(k.startswith("contraste_concrecion") for k in _correr(intermedio))
    assert not any(k.startswith("contraste_concrecion") for k in _correr(d, concreciones={}))
    # Solo entre propuestas: si el rival solo habla del tema, no hay contraste.
    habla = replace(d, propuestas=props[:1], afirmaciones=(_af(3, B.actor_id, CAMPO.id),))
    assert not any(k.startswith("contraste_concrecion") for k in _correr(habla))


# --- bandeja de posibles contrastes


def _lado(n: int, actor: int, tema: int, texto: str = "Texto de la propuesta") -> Lado:
    return Lado("propuesta", n, f"prop-{n}", actor, tema, texto, "propuesta", HOY)


LADOS = (_lado(1, 1, 10), _lado(2, 2, 10, "Construir 3 presas"), _lado(3, 2, 11), _lado(4, 3, 10))
TEMAS = {10: "Agua", 11: "Campo"}
RIVALES = {2: "Actor B", 3: "Actor C"}


def test_los_posibles_son_pares_tema_rival_donde_los_dos_proponen() -> None:
    ps = posibles(LADOS, candidato=(1, "Actor A"), rivales=RIVALES, temas=TEMAS)
    temas_candidato = {x.tema_id for x in LADOS if x.actor_id == 1}
    esperados = {
        (x.tema_id, x.actor_id) for x in LADOS if x.actor_id in RIVALES and x.tema_id in temas_candidato
    }
    assert {(p.tema_id, p.rival_id) for p in ps} == esperados
    revisado = {(ps[0].tema_id, ps[0].rival_id, ps[0].huella)}
    restantes = posibles(LADOS, candidato=(1, "Actor A"), rivales=RIVALES, temas=TEMAS, revisados=revisado)
    assert len(restantes) == len(ps) - 1
    # Si un lado suma una propuesta, cambia la huella y el par vuelve.
    mas = (*LADOS, _lado(5, ps[0].rival_id, ps[0].tema_id))
    otra = posibles(mas, candidato=(1, "Actor A"), rivales=RIVALES, temas=TEMAS, revisados=revisado)
    assert len(otra) == len(ps)
    assert posibles(LADOS, candidato=None, rivales=RIVALES, temas=TEMAS) == []


def test_confirmar_pide_oracion_sin_numeros_nuevos() -> None:
    p = next(
        x for x in posibles(LADOS, candidato=(1, "Actor A"), rivales=RIVALES, temas=TEMAS) if x.rival_id == 2
    )
    c = confirmar(p, "Actor B propone construir 3 presas; Actor A no dice cuántas.", hoy=HOY, dias=30)
    assert {e.clave for e in c.evidencia} == {x.clave for x in p.lados}
    assert c.actores == (p.candidato_id, p.rival_id) and c.caducidad > c.fecha
    with pytest.raises(ContrasteInvalido, match="números"):
        confirmar(p, "Actor B propone 7 presas.", hoy=HOY, dias=30)
    with pytest.raises(ContrasteInvalido):
        confirmar(p, "   ", hoy=HOY, dias=30)


# --- Fase 4 (dic 2026): el tema sin clasificar («otro») no es un tema de discurso


def test_el_tema_sin_clasificar_no_da_hallazgos_de_tema() -> None:
    """«No cabe en los anteriores» agrupa lo que no tiene tema: decir que dos actores lo disputan, que
    solo uno habla de él o comparar su concreción no describe nada."""
    otro = TemaDiscurso(99, TEMA_SIN_CLASIFICAR, "No cabe en los anteriores", con_ambito=False)
    d = Discurso(
        (A, B),
        (AGUA, otro),
        (_af(1, A.actor_id, otro.id), _af(2, B.actor_id, otro.id), _af(3, A.actor_id, AGUA.id)),
        (
            _prop(1, A.actor_id, otro.id, "compromiso_cifra_fecha"),
            _prop(2, B.actor_id, otro.id, "idea_general"),
            _prop(3, A.actor_id, AGUA.id, "propuesta"),
        ),
        (),
    )
    hs = _correr(d)
    assert not [k for k in hs if k.split(":")[1] == TEMA_SIN_CLASIFICAR]
    assert "tema_exclusivo:agua" in hs  # los demás temas siguen igual


def test_solo_un_actor_en_el_tema_sin_clasificar_no_es_tema_exclusivo() -> None:
    otro = TemaDiscurso(99, TEMA_SIN_CLASIFICAR, "No cabe en los anteriores", con_ambito=False)
    d = Discurso((A, B), (otro,), (_af(1, A.actor_id, otro.id),), (), ())
    assert _correr(d) == {}
