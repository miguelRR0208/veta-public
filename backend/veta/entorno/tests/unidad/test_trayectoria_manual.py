"""Trayectoria capturada a mano (IC-06) y pistas (E8, sesión 5): reglas puras."""

from dataclasses import replace
from datetime import date

from veta.entorno.dominio import trayectoria_manual as t

HOY = date(2026, 11, 10)
CAT = t.CatalogosTrayectoria(
    actores=frozenset({"villegas"}),
    tipos=frozenset({"iniciativa", "punto_acuerdo", "votacion", "cargo", "comision"}),
    autorias=frozenset({"propia", "suscriptor", "adhesion"}),
    sentidos=frozenset({"a_favor", "en_contra", "abstencion", "ausente"}),
)
CARGO = t.EntradaTrayectoria(
    actor="villegas",
    fecha=date(2024, 9, 15),
    tipo="cargo",
    descripcion="Presidente municipal de Zacatecas",
    fuente_oficial_url="https://periodico.oficial/acta.pdf",
)


def test_un_registro_con_fuente_entra_verificado() -> None:
    assert t.evaluar(CARGO, CAT, hoy=HOY, afirmacion_existe=False) == []
    assert t.estado(CARGO) == "verificado"


def test_una_pista_necesita_su_afirmacion_y_entra_por_verificar() -> None:
    pista = replace(CARGO, fuente_oficial_url="")
    assert any("pista" in e for e in t.evaluar(pista, CAT, hoy=HOY, afirmacion_existe=False))
    ligada = replace(pista, pista_de="lote_001-001")
    assert any("no existe" in e for e in t.evaluar(ligada, CAT, hoy=HOY, afirmacion_existe=False))
    assert t.evaluar(ligada, CAT, hoy=HOY, afirmacion_existe=True) == []
    assert t.estado(ligada) == "por_verificar_fuente"


def test_autoria_y_sentido_del_voto_solo_donde_aplican() -> None:
    errores = t.evaluar(
        replace(CARGO, autoria="propia", sentido_voto="a_favor"), CAT, hoy=HOY, afirmacion_existe=False
    )
    assert any("autoria" in e for e in errores) and any("sentido_voto" in e for e in errores)
    votacion = replace(CARGO, tipo="votacion")
    assert any("necesita el sentido" in e for e in t.evaluar(votacion, CAT, hoy=HOY, afirmacion_existe=False))
    iniciativa = replace(CARGO, tipo="iniciativa", autoria="adhesion")
    assert t.evaluar(iniciativa, CAT, hoy=HOY, afirmacion_existe=False) == []


def test_lo_que_no_se_puede_guardar_sale_junto() -> None:
    malo = replace(
        CARGO,
        actor="nadie",
        tipo="otro",
        fecha=date(2027, 1, 1),
        descripcion=" ",
        fuente_oficial_url="ftp://x",
    )
    errores = t.evaluar(malo, CAT, hoy=HOY, afirmacion_existe=False)
    for parte in ("actor:", "tipo:", "fecha:", "descripcion:", "fuente_oficial_url:"):
        assert any(e.startswith(parte) for e in errores), parte


def test_ids_propios_sin_chocar() -> None:
    assert t.siguiente_id("villegas", []) == "m-villegas-0001"
    assert (
        t.siguiente_id("villegas", ["m-villegas-0001", "m-villegas-0007", "t-1", "m-quirozx-0009"])
        == "m-villegas-0008"
    )
    assert t.validar_fuente("https://x.mx/a") == [] and t.validar_fuente("x.mx") != []


def test_la_autoria_en_la_gaceta_no_depende_de_los_acentos() -> None:
    from veta.entorno.dominio.sitl import autoria_gaceta

    pieza = "Iniciativa con proyecto de decreto, a cargo del diputado Tomás Rentería Ibarra, del Grupo"
    assert autoria_gaceta(pieza, "renteria", "tomas renteria ibarra") == "autor"
    assert autoria_gaceta(pieza, "villegas", "rodrigo villegas") == "suscriptor"
