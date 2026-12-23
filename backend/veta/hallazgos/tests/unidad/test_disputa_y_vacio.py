"""9 dic 2026: «le disputan su tema» (R-03), «vacío del actor» (R-13) y la concreción solo en temas de
gobierno. Dominio puro, sintéticos."""

from dataclasses import replace
from datetime import date, timedelta
from typing import Any

from veta.hallazgos.dominio.hallazgo import HallazgoPropuesto, numeros
from veta.hallazgos.dominio.motor import (
    AfirmacionDiscurso,
    Antecedente,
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
C = Contendiente(3, "Actor C", es_candidato=False)
CAMPO = TemaDiscurso(11, "campo", "Campo", con_ambito=True)
AGUA = TemaDiscurso(10, "agua", "Agua", con_ambito=True)
SALUD = TemaDiscurso(12, "salud", "Salud", con_ambito=True)
ALIANZA = TemaDiscurso(13, "alianza_politica", "Alianzas", con_ambito=True)
CONCRECIONES = {
    "idea_general": (1, "Idea general"),
    "propuesta": (2, "Propuesta"),
    "compromiso": (3, "Compromiso"),
}

_n = iter(range(1, 10_000))


def _af(
    actor: int, tema: int, dias_atras: int = 10, doc: int | None = None, **cambios: object
) -> AfirmacionDiscurso:
    n = next(_n)
    datos: dict[str, object] = {
        "id": n, "clave": f"l-{n:03d}", "actor_id": actor, "tema_id": tema, "documento_id": doc or n,
        "fecha": HOY - timedelta(days=dias_atras), "medio_propio": False, "verificada": True,
    }  # fmt: skip
    datos.update(cambios)
    return AfirmacionDiscurso(**datos)  # type: ignore[arg-type]


def _prop(actor: int, tema: int, dias_atras: int, concrecion: str = "propuesta") -> PropuestaDiscurso:
    n = next(_n)
    f = HOY - timedelta(days=dias_atras)
    return PropuestaDiscurso(n, f"prop-{n}", actor, tema, f, True, concrecion, primera=f)


def _correr(d: Discurso, **cambios: object) -> dict[str, HallazgoPropuesto]:
    opciones: dict[str, object] = {
        "desde": DESDE, "hoy": HOY, "minimo_afirmaciones": 3, "minimo_documentos": 2, "dias": 30,
        "concreciones": CONCRECIONES,
    }  # fmt: skip
    opciones.update(cambios)
    return {h.clave_regla: h for h in reglas_discurso(d, **opciones)}  # type: ignore[arg-type]


# A propuso del campo hace tres años; en la ventana B habla del campo cuatro veces y A una.
PRIMERA_A = _prop(A.actor_id, CAMPO.id, dias_atras=1100)
DE_B = tuple(_af(B.actor_id, CAMPO.id) for _ in range(4))
DE_A = (_af(A.actor_id, CAMPO.id),)


def _base(**cambios: Any) -> Discurso:
    d = Discurso((A, B), (CAMPO,), DE_B + DE_A, (PRIMERA_A,), ())
    return replace(d, **cambios)


# ------------------------------------------------------------------------------- R-03 le disputan su tema


def test_le_disputan_su_tema_si_el_rival_habla_mas_y_el_candidato_propuso_primero() -> None:
    h = _correr(_base())[f"le_disputan_su_tema:campo:{B.actor_id}"]
    assert h.tipo == "le_disputan_su_tema" and set(h.actores) == {A.actor_id, B.actor_id}
    assert h.oracion == (
        "En «Campo», Actor B habla del tema más que Actor A, aunque Actor A es el único que lo ha propuesto."
    )
    assert numeros(h.oracion) == []  # decisión AB: los conteos van a la base de cálculo
    assert "Actor B 4 afirmaciones" in (h.base_calculo or "") and PRIMERA_A.clave in (h.base_calculo or "")
    assert ("propuesta", PRIMERA_A.id) in {(e.tipo, e.referencia_id) for e in h.evidencia}
    assert h.datos["disputa"]["n_rival"] == 4 and h.datos["disputa"]["motivo"] == "solo_el"


def test_le_disputan_su_tema_si_el_rival_propuso_despues() -> None:
    despues_b = _prop(B.actor_id, CAMPO.id, dias_atras=400)
    h = _correr(_base(propuestas=(PRIMERA_A, despues_b)))[f"le_disputan_su_tema:campo:{B.actor_id}"]
    assert (
        h.oracion.endswith("aunque Actor A lo propuso primero.") and h.datos["disputa"]["motivo"] == "primero"
    )


def test_le_disputan_su_tema_cuenta_la_trayectoria_como_antecedente() -> None:
    tray = Antecedente(A.actor_id, CAMPO.id, HOY - timedelta(days=4000), "lxii-ini-1")
    h = _correr(_base(propuestas=(), antecedentes=(tray,)))[f"le_disputan_su_tema:campo:{B.actor_id}"]
    assert h.datos["disputa"]["primera_origen"] == "trayectoria"


def test_no_le_disputan_si_el_rival_llego_antes_o_no_llega_al_minimo() -> None:
    antes_b = _prop(B.actor_id, CAMPO.id, dias_atras=2000)
    assert not any(k.startswith("le_disputan") for k in _correr(_base(propuestas=(PRIMERA_A, antes_b))))
    assert not any(k.startswith("le_disputan") for k in _correr(_base(), minimo_afirmaciones=5))
    iguales = _base(afirmaciones=DE_B + tuple(_af(A.actor_id, CAMPO.id) for _ in range(4)))
    assert not any(k.startswith("le_disputan") for k in _correr(iguales))


def test_le_disputan_por_lo_que_hablaba_antes_si_nadie_propuso() -> None:
    antes = tuple(_af(A.actor_id, CAMPO.id, dias_atras=200) for _ in range(3))
    h = _correr(_base(propuestas=(), afirmaciones=DE_B + antes))[f"le_disputan_su_tema:campo:{B.actor_id}"]
    assert h.oracion.endswith("aunque Actor A hablaba más de él antes.")
    assert h.datos["disputa"]["antes_candidato"] == 3 and h.datos["disputa"]["antes_rival"] == 0


def test_si_los_dos_proponen_la_disputa_va_dentro_del_tema_disputado() -> None:
    en_ventana = (
        PRIMERA_A,
        _prop(A.actor_id, CAMPO.id, dias_atras=5),
        _prop(B.actor_id, CAMPO.id, dias_atras=5),
    )
    hs = _correr(_base(propuestas=en_ventana))
    assert not any(k.startswith("le_disputan") for k in hs)
    h = hs["tema_disputado:campo"]
    assert h.oracion == (
        "Actor A y Actor B tienen propuestas sobre «Campo». Actor B habla del tema más que Actor A, aunque "
        "Actor A lo propuso primero."
    )
    assert h.datos["disputas"][0]["rival"] == "Actor B"
    assert {e.referencia_id for e in h.evidencia} >= {a.id for a in DE_B}


def test_los_temas_que_no_son_de_gobierno_no_tienen_disputa_ni_concrecion() -> None:
    afs = (*(_af(B.actor_id, ALIANZA.id) for _ in range(4)), _af(A.actor_id, ALIANZA.id))
    props = (
        _prop(A.actor_id, ALIANZA.id, dias_atras=1100),
        _prop(A.actor_id, ALIANZA.id, dias_atras=5, concrecion="compromiso"),
        _prop(B.actor_id, ALIANZA.id, dias_atras=5, concrecion="idea_general"),
    )
    hs = _correr(Discurso((A, B), (ALIANZA,), afs, props, ()))
    assert not any(k.startswith(("le_disputan", "contraste_concrecion")) for k in hs)
    # Lo mismo con un tema que la campaña excluyó.
    campo = Discurso((A, B), (CAMPO,), DE_B + DE_A, tuple(replace(p, tema_id=CAMPO.id) for p in props), ())
    assert any(k.startswith("contraste_concrecion") for k in _correr(campo))
    assert not any(k.startswith("contraste_concrecion") for k in _correr(campo, excluidos_vacio=("campo",)))


# -------------------------------------------------------------------------------- R-13 vacío del actor


def _vacio() -> Discurso:
    afs = (
        *(_af(A.actor_id, AGUA.id) for _ in range(2)),
        *(_af(C.actor_id, AGUA.id) for _ in range(2)),  # agua: 4 de los demás
        *(_af(A.actor_id, SALUD.id) for _ in range(3)),  # salud: 3
        _af(A.actor_id, CAMPO.id),  # campo: 1, no llega al mínimo
        *(_af(A.actor_id, ALIANZA.id) for _ in range(5)),  # no es tema de gobierno
        *(_af(B.actor_id, CAMPO.id) for _ in range(2)),  # B: 2 documentos, solo de campo
    )
    return Discurso((A, B, C), (AGUA, CAMPO, SALUD, ALIANZA), afs, (), ())


def test_vacio_del_actor_lista_los_temas_de_los_que_hablan_los_demas() -> None:
    h = _correr(_vacio())[f"vacio_del_actor:{B.actor_id}"]
    assert h.tipo == "vacio_del_actor" and h.actores == (B.actor_id,)
    assert h.oracion == (
        "Actor B no tiene afirmaciones sobre «Agua» y «Salud» de los que sí hablan otros contendientes en la "
        "ventana."
    )
    assert numeros(h.oracion) == []
    assert [t["tema"] for t in h.datos["temas"]] == ["Agua", "Salud"]
    assert h.datos["temas"][0]["quienes"] == [{"nombre": "Actor A", "n": 2}, {"nombre": "Actor C", "n": 2}]
    assert set(h.temas) == {AGUA.id, SALUD.id}


def test_vacio_del_actor_pide_base_suficiente() -> None:
    assert f"vacio_del_actor:{B.actor_id}" not in _correr(_vacio(), minimo_documentos=3)
    # Actor C tiene 2 documentos y no habla de salud ni de campo (3 de los demás en cada uno).
    temas_c = {t["tema"] for t in _correr(_vacio())[f"vacio_del_actor:{C.actor_id}"].datos["temas"]}
    assert temas_c == {"Salud", "Campo"}


def test_vacio_del_actor_con_muchos_temas_nombra_tres() -> None:
    temas = tuple(TemaDiscurso(100 + i, f"t{i}", f"Tema {chr(65 + i)}", True) for i in range(5))
    afs = tuple(_af(A.actor_id, t.id) for t in temas for _ in range(3)) + tuple(
        _af(B.actor_id, CAMPO.id) for _ in range(2)
    )
    h = _correr(Discurso((A, B), (*temas, CAMPO), afs, (), ()))[f"vacio_del_actor:{B.actor_id}"]
    assert "«Tema A», «Tema B», «Tema C» y otros temas" in h.oracion and len(h.datos["temas"]) == 5
