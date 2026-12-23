"""Reglas RT-18 de la tabla 8 del contrato (hallazgos del prototipo). Puras, sin base de datos.

Datos sintéticos: ningún nombre, cifra ni frase sale de la campaña real.
"""

from datetime import date

from veta.hallazgos.dominio.importacion import (
    COLUMNAS_REQUERIDAS,
    MIEMBRO,
    Problema,
    Ubicada,
    faltantes,
    ids_de_evidencia,
    validar,
)

ACTORES = {"actor_a", "actor_b"}
TEMAS = {"tema_uno", "tema_dos"}
ENTIDADES = ("32",)
UBICADAS = {
    "afi-001": [Ubicada("afirmacion", 11, "afi-001")],
    "res_001": [Ubicada("encuesta_resultado", 21, "res_001")],
    "enc_x": [Ubicada("encuesta", 31, "enc_x")],
}


def fila(**cambios: str) -> dict[str, str]:
    base = {
        "hallazgo_id": "h-0001",
        "fecha": "2026-10-30",
        "oracion": "Una oración de prueba",
        "tipo": "riesgo",
        "actores": "actor_a",
        "temas": "tema_uno",
        "municipios_clave": "32010",
        "evidencia": "afi-001;res_001",
        "confianza": "alta",
        "caducidad": "2026-12-15",
        "estado_revision": "borrador",
        "notas": "",
    }
    return base | cambios


def correr(*filas: dict[str, str], ubicadas=UBICADAS, existentes: set[str] | None = None):  # type: ignore[no-untyped-def]
    return validar(
        list(filas),
        actores=ACTORES,
        temas=TEMAS,
        ubicadas=ubicadas,
        entidades=ENTIDADES,
        existentes=existentes or set(),
    )


def reglas(resultado, accion: str | None = None) -> list[str]:  # type: ignore[no-untyped-def]
    return [p.regla for p in resultado.problemas if accion is None or p.accion == accion]


def test_un_hallazgo_valido_pasa_en_borrador_con_su_evidencia() -> None:
    r = correr(fila())
    assert r.problemas == []
    assert (r.filas_leidas, r.filas_cargadas) == (1, 1)
    h = r.hallazgos[0]
    assert h["hallazgo_id"] == "h-0001"
    assert h["fecha"] == date(2026, 10, 30)
    assert h["caducidad"] == date(2026, 12, 15)
    assert h["estado"] == "borrador"
    assert h["actores"] == ["actor_a"]
    assert h["temas"] == ["tema_uno"]
    assert h["municipios"] == ["32010"]
    assert h["evidencia"] == [("afirmacion", 11, "afi-001"), ("encuesta_resultado", 21, "res_001")]


def test_ids_de_evidencia_junta_los_ids_de_todas_las_filas_sin_vacios_ni_repetidos() -> None:
    filas = [fila(evidencia="a;b; ;a"), fila(hallazgo_id="h-0002", evidencia=" c ;;b")]
    assert ids_de_evidencia(filas) == {"a", "b", "c"}


def test_un_estado_revisado_o_descartado_del_paquete_entra_como_borrador_con_aviso() -> None:
    r = correr(fila(estado_revision="revisado", notas="Nota original"))
    h = r.hallazgos[0]
    assert h["estado"] == "borrador"
    assert "revisado" in h["notas"]
    assert "Nota original" in h["notas"]
    assert reglas(r, "avisar") == ["estado_no_importado"]


def test_un_estado_fuera_de_catalogo_detiene_el_registro() -> None:
    r = correr(fila(estado_revision="aprobado"))
    assert r.hallazgos == []
    assert reglas(r, "detener") == ["valor_fuera_catalogo"]


def test_tipo_y_confianza_fuera_de_catalogo_detienen() -> None:
    r = correr(fila(tipo="rumor", confianza="altisima"))
    assert r.hallazgos == []
    assert reglas(r, "detener") == ["valor_fuera_catalogo", "valor_fuera_catalogo"]


def test_las_fechas_deben_ser_aaaa_mm_dd() -> None:
    r = correr(fila(fecha="30/10/2026", caducidad="pronto"))
    assert r.hallazgos == []
    assert [p.columna for p in r.problemas if p.accion == "detener"] == ["fecha", "caducidad"]


def test_la_caducidad_no_puede_ser_anterior_a_la_fecha() -> None:
    r = correr(fila(fecha="2026-10-30", caducidad="2026-10-01"))
    assert r.hallazgos == []
    assert reglas(r, "detener") == ["valor_imposible"]


def test_id_vacio_mal_formado_o_repetido_detiene() -> None:
    r = correr(fila(hallazgo_id=""), fila(hallazgo_id="x-1"), fila(), fila())
    assert [h["hallazgo_id"] for h in r.hallazgos] == ["h-0001"]
    assert reglas(r, "detener") == ["valor_ilegible", "valor_ilegible", "territorio_faltante_o_duplicado"]


def test_una_oracion_vacia_detiene() -> None:
    r = correr(fila(oracion="  "))
    assert r.hallazgos == []
    assert reglas(r, "detener") == ["valor_ilegible"]


def test_sin_evidencia_el_hallazgo_no_pasa() -> None:
    r = correr(fila(evidencia=""))
    assert r.hallazgos == []
    assert reglas(r, "detener") == ["hallazgo_sin_evidencia"]


def test_si_ningun_id_de_evidencia_existe_no_pasa() -> None:
    r = correr(fila(evidencia="nada-1;nada-2"))
    assert r.hallazgos == []
    assert reglas(r, "detener") == ["hallazgo_sin_evidencia"]


def test_si_solo_algunos_ids_existen_pasa_con_un_aviso_por_cada_faltante() -> None:
    r = correr(fila(evidencia="afi-001;nada-1;nada-2"))
    assert [e[2] for e in r.hallazgos[0]["evidencia"]] == ["afi-001"]
    avisos = [p for p in r.problemas if p.accion == "avisar"]
    assert [p.valor for p in avisos] == ["nada-1", "nada-2"]
    assert {p.regla for p in avisos} == {"clave_inexistente"}


def test_un_id_que_esta_en_dos_tablas_no_se_adivina() -> None:
    ubicadas = UBICADAS | {
        "doble": [Ubicada("afirmacion", 1, "doble"), Ubicada("propuesta", 2, "doble")],
    }
    r = correr(fila(evidencia="afi-001;doble"), ubicadas=ubicadas)
    assert [e[2] for e in r.hallazgos[0]["evidencia"]] == ["afi-001"]
    assert reglas(r, "avisar") == ["evidencia_ambigua"]

    solo_doble = correr(fila(evidencia="doble"), ubicadas=ubicadas)
    assert solo_doble.hallazgos == []
    assert reglas(solo_doble, "detener") == ["hallazgo_sin_evidencia"]


def test_la_evidencia_repetida_se_liga_una_sola_vez() -> None:
    r = correr(fila(evidencia="afi-001;afi-001"))
    assert r.hallazgos[0]["evidencia"] == [("afirmacion", 11, "afi-001")]


def test_actores_y_temas_fuera_del_catalogo_se_omiten_con_aviso_y_no_se_guardan() -> None:
    r = correr(fila(actores="actor_a;persona_x", temas="tema_uno;tema_raro"))
    h = r.hallazgos[0]
    assert h["actores"] == ["actor_a"]
    assert h["temas"] == ["tema_uno"]
    avisos = [p for p in r.problemas if p.accion == "avisar"]
    assert {p.columna for p in avisos} == {"actores", "temas"}


def test_el_aviso_de_un_actor_desconocido_no_repite_su_nombre() -> None:
    # R4 y R5: lo que no es del catálogo no se guarda, ni siquiera en las incidencias.
    r = correr(fila(actores="actor_a;persona_x"))
    texto = " ".join(f"{p.detalle} {p.valor}" for p in r.problemas)
    assert "persona_x" not in texto


def test_municipios_mal_escritos_se_omiten_y_los_de_otro_estado_se_guardan_con_aviso() -> None:
    r = correr(fila(municipios_clave="32010;3201;14025;"))
    assert r.hallazgos[0]["municipios"] == ["32010", "14025"]
    assert reglas(r, "avisar") == ["clave_inexistente", "clave_inexistente"]


def test_sin_actores_temas_ni_municipios_es_valido() -> None:
    r = correr(fila(actores="", temas="", municipios_clave=""))
    assert r.problemas == []
    h = r.hallazgos[0]
    assert (h["actores"], h["temas"], h["municipios"]) == ([], [], [])


def test_lo_que_la_campana_ya_tiene_no_se_toca_ni_se_cuenta_como_problema() -> None:
    r = correr(fila(), fila(hallazgo_id="h-0002"), existentes={"h-0001"})
    assert [h["hallazgo_id"] for h in r.hallazgos] == ["h-0002"]
    assert r.ya_existentes == 1
    assert r.problemas == []
    assert r.filas_leidas == 2


def test_un_registro_detenido_lleva_su_fila_y_su_registro_original() -> None:
    r = correr(fila(), fila(hallazgo_id="h-0002", tipo="rumor"))
    p: Problema = next(p for p in r.problemas if p.accion == "detener")
    assert (p.fila, p.miembro, p.columna, p.valor) == (3, MIEMBRO, "tipo", "rumor")
    assert p.registro is not None
    assert p.registro["hallazgo_id"] == "h-0002"


def test_faltantes_pide_la_tabla_y_sus_columnas() -> None:
    assert faltantes({}) == [(MIEMBRO, None)]
    tabla = [{c: "" for c in COLUMNAS_REQUERIDAS[MIEMBRO] if c != "caducidad"}]
    assert faltantes({MIEMBRO: tabla}) == [(MIEMBRO, "caducidad")]
    completa = [{c: "" for c in COLUMNAS_REQUERIDAS[MIEMBRO]}]
    assert faltantes({MIEMBRO: completa}) == []
