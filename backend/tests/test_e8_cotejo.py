"""E8, sesión 2: siembra del verificador y cotejo de cifras contra `oro.indicador_valor` (entorno,
territorial y plataforma). Datos sintéticos; los esperados se calculan con ellos."""

import csv
import hashlib
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command

from veta.entorno.adaptadores import semillas as semillas_discurso
from veta.entorno.adaptadores.orm.discurso import CifraCitada
from veta.entorno.adaptadores.orm.verificacion import CifraIndicador, EscenarioEncuesta, MetricaSerie
from veta.entorno.adaptadores.tareas.verificacion import cotejar, sembrar_verificacion
from veta.entorno.dominio.cifras import CONCLUYENTES
from veta.entorno.dominio.temas_trayectoria import SIN_TEMA, tema_de
from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.entorno.tests.privado import raiz_privada
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.plataforma.aplicacion import catalogo_actores
from veta.territorial.adaptadores.orm.indicadores import Indicador, Metodologia
from veta.territorial.adaptadores.orm.territorio import Territorio
from veta.territorial.adaptadores.orm.valores import IndicadorValor

pytestmark = pytest.mark.django_db(transaction=True)

TRIMESTRES = [
    (date(2025, 1, 1), date(2025, 3, 31), Decimal("100.5")),
    (date(2025, 4, 1), date(2025, 6, 30), Decimal("110.25")),
    (date(2025, 7, 1), date(2025, 9, 30), Decimal("120")),
    (date(2025, 10, 1), date(2025, 12, 31), Decimal("130.75")),
]
SUMA = sum((v for _, _, v in TRIMESTRES), Decimal(0))


def _escribir(carpeta: Path, nombre: str, filas: list[dict[str, str]]) -> None:
    with (carpeta / nombre).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


def _liga(texto: str, indicador: str = "", motivo: str = "", **otros: str) -> dict[str, str]:
    fila = {
        "indicador_texto": texto,
        "indicador": indicador,
        "territorio": "",
        "agregacion": "unico",
        "factor": "1",
        "tolerancia_relativa": "0",
        "tolerancia_absoluta": "0",
        "motivo": motivo,
        "nota": "",
    }
    fila.update(otros)
    return fila


def _vinculo(actor: str) -> dict[str, str]:
    return {
        "actor": actor,
        "vinculado": "partido_x",
        "tipo": "militante_de",
        "desde": "",
        "hasta": "",
        "nota": "",
    }


def _c(cifra_id: str, indicador: str, valor: str, **otros: str) -> dict[str, str]:
    return {**base.CIFRA, "cifra_id": cifra_id, "indicador": indicador, "valor": valor, **otros}


@pytest.fixture
def semillas(tmp_path: Path) -> Path:
    carpeta = tmp_path / "semillas"
    carpeta.mkdir()
    _escribir(
        carpeta,
        "cifras_indicadores.csv",
        [
            _liga("remesas", "I-061", territorio="32", agregacion="suma", tolerancia_relativa="0.05"),
            _liga("programa", motivo="sin_registro_publico"),
            _liga("encuesta", motivo="cifra_de_encuesta"),
        ],
    )
    _escribir(
        carpeta,
        "periodos_nombrados.csv",
        [{"nombre": "este año", "inicio": "2025-01-01", "fin": "", "nota": ""}],
    )
    _escribir(carpeta, "escenarios_encuesta.csv", [{"clave": "base", "nombre": "Base", "nota": ""}])
    _escribir(carpeta, "casas_encuestadoras.csv", [{"clave": "casaa", "nombre": "Casa A", "alias": ""}])
    _escribir(
        carpeta,
        "metricas_serie.csv",
        [
            {"metrica": "intencion_bruta", "grupo": "candidato"},
            {"metrica": "preferencia_partido", "grupo": "partido"},
        ],
    )
    _escribir(
        carpeta,
        "vinculos_actores.csv",
        [_vinculo("actor_a"), _vinculo("fuera")],
    )
    (carpeta / "periodos_no_declarados.txt").write_text("anual\n", encoding="utf-8")
    return carpeta


@pytest.fixture
def preparado(catalogos: None, settings: Any, tmp_path: Path, semillas: Path) -> Path:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    conjunto = Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")
    cerca = str((SUMA * Decimal("1.03")).quantize(Decimal("0.01")))
    cifras = [
        _c("cif-cerca", "remesas", cerca, periodo_referido="2025"),
        _c("cif-lejos", "remesas", str(SUMA * 2), periodo_referido="anual"),
        _c("cif-juicio", "programa", "7", estado="inconsistente_consigo_mismo"),
        _c("cif-encuesta", "encuesta", "30", estado="coincide"),
        _c("cif-a", "programa", "10", periodo_referido="2024"),
        _c("cif-b", "programa", "20", periodo_referido="2024"),
        _c("cif-sin-liga", "otra_cosa", "3"),
    ]
    base._importar(conjunto, settings, cifras_citadas=cifras)
    _valores_oficiales()
    return semillas


def _valores_oficiales() -> None:
    indicador = Indicador.objects.get(clave="I-061")
    version = Version.objects.create(
        conjunto=Conjunto.objects.get(fuente__clave="F-04"),
        sha256="e8" * 32,
        ruta="remesas.csv",
        nombre_original="remesas.csv",
        bytes=1,
        fecha_obtencion="2026-11-09T00:00:00Z",
        fecha_corte=date(2025, 12, 31),
        mecanismo_usado_id="M-02",
        obtenido_por="sistema",
        estado_id="procesada",
        ficha={},
    )
    for inicio, fin, valor in TRIMESTRES:
        IndicadorValor.objects.create(
            indicador=indicador,
            territorio=Territorio.objects.get(cvegeo="32"),
            periodo_inicio=inicio,
            periodo_fin=fin,
            periodo_etiqueta=f"{inicio:%Y-%m}",
            metodologia=Metodologia.objects.filter(indicador=indicador).first(),  # type: ignore[misc]
            valor=valor,
            origen_id="publicado",
            version=version,
        )


def _estado(cifra_id: str) -> tuple[Any, ...]:
    c = CifraCitada.objects.get(cifra_id=cifra_id)
    return c.estado_id, c.estado_origen_id, c.motivo_id


def test_la_siembra_crea_lo_que_falta_una_sola_vez_y_respeta_lo_editado(preparado: Path) -> None:
    r = sembrar_verificacion(preparado)
    assert (r.ligas, r.periodos, r.escenarios, r.metricas, r.vinculos) == (3, 1, 1, 2, 1)
    assert r.vinculos_sin_actor == ["fuera"]
    liga = CifraIndicador.objects.get(indicador_texto="remesas")
    assert liga.indicador_id == Indicador.objects.get(clave="I-061").pk
    assert catalogo_actores.partidos_de("actor_a", date(2026, 10, 1)) == ["partido_x"]
    EscenarioEncuesta.objects.filter(clave="base").update(nombre="Editado en el panel")
    otra = sembrar_verificacion(preparado)
    assert (otra.ligas, otra.periodos, otra.escenarios, otra.metricas, otra.vinculos) == (0, 0, 0, 0, 0)
    assert EscenarioEncuesta.objects.get(clave="base").nombre == "Editado en el panel"
    assert MetricaSerie.objects.count() == 2


def test_el_cotejo_escribe_estado_valor_oficial_y_rastro(preparado: Path) -> None:
    sembrar_verificacion(preparado)
    CifraCitada.objects.filter(cifra_id="cif-sin-liga").update(
        estado_origen_id="persona", estado_id="difiere"
    )
    r = cotejar()
    cerca = CifraCitada.objects.get(cifra_id="cif-cerca")
    assert (cerca.estado_id, cerca.estado_origen_id, cerca.valor_oficial) == ("coincide", "calculado", SUMA)
    assert (cerca.periodo_inicio, cerca.periodo_fin) == (date(2025, 1, 1), date(2025, 12, 31))
    assert len(cerca.cotejo["valores"]) == len(TRIMESTRES)
    assert cerca.indicador_id == Indicador.objects.get(clave="I-061").pk
    assert (cerca.fuente_oficial_comparable or "").startswith("I-061")
    lejos = CifraCitada.objects.get(cifra_id="cif-lejos")
    assert (lejos.estado_id, lejos.cotejo["marcas"]) == ("difiere", ["periodo_no_declarado"])
    assert _estado("cif-juicio") == ("inconsistente_consigo_mismo", "paquete", "sin_registro_publico")
    assert _estado("cif-encuesta") == ("coincide", "paquete", None)
    assert _estado("cif-sin-liga") == ("difiere", "persona", None)
    assert _estado("cif-a")[:2] == _estado("cif-b")[:2] == ("inconsistente_consigo_mismo", "calculado")
    assert CifraCitada.objects.get(cifra_id="cif-a").cotejo["inconsistente_con"] == ["cif-b"]
    assert (r.revisadas, r.omitidas_persona, r.omitidas_encuesta) == (5, 1, 1)
    assert cotejar().cambiadas == 0  # idempotente


def test_un_paquete_nuevo_no_pisa_lo_que_calculo_veta(preparado: Path, settings: Any) -> None:
    sembrar_verificacion(preparado)
    cotejar()
    conjunto = Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")
    otra = [_c("cif-cerca", "remesas", "1", periodo_referido="2025", valor_oficial="99")]
    base._importar(conjunto, settings, cifras_citadas=otra)
    cerca = CifraCitada.objects.get(cifra_id="cif-cerca")
    assert (cerca.estado_id, cerca.estado_origen_id, cerca.valor_oficial) == ("coincide", "calculado", SUMA)
    cotejar()
    assert CifraCitada.objects.get(cifra_id="cif-cerca").estado_id == "difiere"  # el valor nuevo ya no cuadra


PAQUETE = os.environ.get("VETA_PAQUETE_DISCURSO")


@pytest.mark.skipif(not PAQUETE or not Path(PAQUETE).is_file(), reason="sin VETA_PAQUETE_DISCURSO")
def test_con_el_paquete_real_no_se_pierde_ningun_juicio_del_analista(
    catalogos: None, settings: Any, tmp_path: Path
) -> None:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    settings.VETA_PRIVADO_DIR = raiz_privada()  # vínculos y ligas reales (cierre de E8)
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    conjunto = Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")
    origen = Path(str(PAQUETE))
    datos = origen.read_bytes()
    sha = hashlib.sha256(datos).hexdigest()
    destino = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    v = Version.objects.create(
        conjunto=conjunto,
        sha256=sha,
        ruta=destino.name,
        nombre_original=origen.name,
        bytes=len(datos),
        fecha_obtencion="2026-11-04T00:00:00Z",
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="recibida",
        ficha={},
    )
    assert base.importar_ok(v.pk).estado == "completa"
    antes = dict(CifraCitada.objects.values_list("cifra_id", "estado_id"))
    r = sembrar_verificacion()
    assert r.vinculos_sin_actor == []  # los vínculos de la semilla apuntan a actores del paquete
    resultado = cotejar()
    ligas = {x.indicador_texto: x.motivo_id for x in CifraIndicador.objects.all()}
    assert set(antes) == set(CifraCitada.objects.values_list("cifra_id", flat=True))
    assert resultado.revisadas + resultado.omitidas_encuesta == len(antes)
    for c in CifraCitada.objects.all():
        if ligas.get(c.indicador_texto) == "cifra_de_encuesta":
            assert (c.estado_id, c.estado_origen_id) == (antes[c.cifra_id], "paquete")
        elif antes[c.cifra_id] in CONCLUYENTES and c.estado_id != antes[c.cifra_id]:
            assert c.estado_id in CONCLUYENTES and c.estado_origen_id == "calculado", c.cifra_id
        assert c.cotejo or ligas.get(c.indicador_texto) == "cifra_de_encuesta", c.cifra_id
    assert cotejar().cambiadas == 0


# --- API: contrato de las cuatro rutas (sesión con segundo factor)

RUTAS = [
    "/api/encuestas",
    "/api/encuestas/tendencia",
    "/api/trayectoria/actor_a",
    "/api/consistencia/actor_a",
]


@pytest.mark.parametrize("ruta", RUTAS)
def test_las_rutas_exigen_sesion(client: Any, ruta: str) -> None:
    assert client.get(ruta).status_code in (401, 403)


def test_encuestas_traen_su_ficha_y_avisos_sin_calificar(preparado: Path, cliente_verificado: Any) -> None:
    sembrar_verificacion(preparado)
    datos = cliente_verificado.get("/api/encuestas").json()
    assert [x["encuesta_id"] for x in datos] == [base.ENCUESTA["encuesta_id"]]
    x = datos[0]
    assert x["casa"] == base.ENCUESTA["casa"]
    assert Decimal(x["margen_error"]) == Decimal(base.ENCUESTA["margen_error"])
    assert (x["tipo_fecha"], x["fecha_serie"]) == ("levantamiento", base.ENCUESTA["levantamiento_fin"])
    assert {a["clave"] for a in x["avisos"]} >= {"registro_por_verificar"}
    assert "sin_margen" not in {a["clave"] for a in x["avisos"]}
    assert "confiabilidad" not in x  # decisión del 9 nov: no se califica
    # Sesión 7: la tarjeta trae todos los resultados y de dónde llegó (el paquete solo se anota).
    assert x["origen"] == "paquete"
    assert (x["doc_id"] is None) == (x["url_nota"] is None)
    assert x["estudio"] is None and x["registro_evidencia"] == ""
    propios = [r for r in base.RESULTADOS if r["encuesta_id"] == x["encuesta_id"]]
    assert sorted(
        (r["escenario"], r["actor"], r["metrica"], Decimal(r["valor"])) for r in x["resultados"]
    ) == sorted((r["escenario"], r["actor_o_partido"], r["metrica"], Decimal(r["valor"])) for r in propios)


def test_tendencia_por_escenario_con_banda_y_candidato_contra_partido(
    preparado: Path, cliente_verificado: Any
) -> None:
    sembrar_verificacion(preparado)
    datos = cliente_verificado.get("/api/encuestas/tendencia").json()
    claves = [(s["grupo"], s["escenario"], s["metrica"], s["actor"]) for s in datos["series"]]
    assert len(claves) == len(set(claves))  # una serie por escenario, métrica y actor: no se mezclan
    candidato = next(s for s in datos["series"] if s["actor"] == "actor_a")
    punto = candidato["puntos"][0]
    assert punto["casa"] == base.ENCUESTA["casa"]  # la línea une solo puntos de la misma casa
    margen = Decimal(base.ENCUESTA["margen_error"])
    valor = Decimal(base.RESULTADOS[0]["valor"])
    assert (Decimal(punto["inferior"]), Decimal(punto["superior"])) == (valor - margen, valor + margen)
    assert {s["grupo"] for s in datos["series"]} >= {"candidato", "partido"}
    diferencia = datos["candidato_contra_partido"]
    esperado = Decimal(base.RESULTADOS[0]["valor"]) - Decimal(base.RESULTADOS[1]["valor"])
    assert [(d["candidato"], d["partido"], Decimal(d["diferencia"]), d["contra"]) for d in diferencia] == [
        ("actor_a", "partido_x", esperado, "partido")  # sin postulación: contra su partido
    ]
    assert datos["candidato_partido_no_comparables"] == []
    solo = cliente_verificado.get("/api/encuestas/tendencia?grupo=partido").json()
    assert {s["grupo"] for s in solo["series"]} == {"partido"}
    assert cliente_verificado.get("/api/encuestas/tendencia?grupo=otra").status_code == 422


def test_trayectoria_y_consistencia_de_un_actor(preparado: Path, cliente_verificado: Any) -> None:
    sembrar_verificacion(preparado)
    cotejar()
    t = cliente_verificado.get("/api/trayectoria/actor_a").json()
    assert len(t["registros"]) == sum(t["por_tipo"].values()) == 1
    assert t["registros"][0]["fuente_oficial_url"]
    # Sesión 7: tema por las palabras del título (semilla editable) o «sin tema».
    reglas = semillas_discurso.reglas_temas_trayectoria()
    for r in t["registros"]:
        assert r["tema_palabras"] == (tema_de(r["descripcion"], reglas) or SIN_TEMA)
    assert sum(t["por_tema_palabras"].values()) == len(t["registros"])
    # Contrato 1.4: sin tema de la fuente, el tema asignado es el de las palabras (o «Sin tema»)
    for r in t["registros"]:
        assert r["temas_fuente"] == [] and r["fecha_precision"] == "dia"
        assert r["tema_origen"] == ("palabras" if r["tema_palabras"] != SIN_TEMA else SIN_TEMA)
    assert isinstance(t["nombres_temas"], dict)
    c = cliente_verificado.get("/api/consistencia/actor_a").json()
    assert (
        sum(c["por_estado"].values()) == len(c["cifras"]) == CifraCitada.objects.filter(vigente=True).count()
    )
    cerca = next(x for x in c["cifras"] if x["cifra_id"] == "cif-cerca")
    assert cerca["estado"] == "coincide" and Decimal(cerca["valor_oficial"]) == SUMA
    assert [Decimal(v["valor"]) for v in cerca["valores_oficiales"]] == [v for _, _, v in TRIMESTRES]
    assert {v["fuente"] for v in cerca["valores_oficiales"]} == {"F-04"}
    assert cerca["valores_oficiales"][0]["fecha_corte"] == "2025-12-31"
    # cada cifra trae lo que dijo el actor: la cita de su afirmación, por su clave
    assert set(c["citas"]) == {x["afirmacion_id"] for x in c["cifras"]}
    assert all(c["citas"][x["afirmacion_id"]]["texto"] for x in c["cifras"])
    assert cliente_verificado.get("/api/trayectoria/no_existe").status_code == 404
    assert cliente_verificado.get("/api/consistencia/no_existe").status_code == 404


def test_el_motor_lee_candidato_contra_partido_de_la_misma_encuesta(preparado: Path) -> None:
    from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm

    sembrar_verificacion(preparado)
    actor = catalogo_actores.catalogo()["actor_a"].id
    [d] = RepositorioMotorOrm().discurso([actor], actor).diferencias
    esperado = Decimal(base.RESULTADOS[0]["valor"]) - Decimal(base.RESULTADOS[1]["valor"])
    assert (d.candidato_id, d.partido, d.diferencia, d.encuesta) == (
        actor,
        "Partido X",
        esperado,
        base.ENCUESTA["encuesta_id"],
    )
    assert d.margen == Decimal(base.ENCUESTA["margen_error"])
    assert (d.contra, d.supera_margen) == ("partido", abs(esperado) > d.margen)


def test_la_semilla_de_postulaciones_cambia_contra_quien_se_compara(
    preparado: Path, cliente_verificado: Any
) -> None:
    """Sesión 9: la postulación sembrada (lo que dice la encuesta) gana sobre el partido del actor; una de una
    encuesta que no está se informa y no se crea."""
    from veta.entorno.adaptadores.orm.verificacion import PostulacionEncuesta

    _escribir(
        preparado,
        "postulaciones_encuesta.csv",
        [
            {"encuesta": base.ENCUESTA["encuesta_id"], "escenario": "base", "actor": "actor_a",
             "postulado_por": "partido_x", "nota": ""},
            {"encuesta": "enc_no_esta", "escenario": "base", "actor": "actor_a", "postulado_por": "partido_x",
             "nota": ""},
        ],
    )  # fmt: skip
    r = sembrar_verificacion(preparado)
    assert r.postulaciones == 1 and len(r.postulaciones_sin_encuesta) == 1
    assert PostulacionEncuesta.objects.count() == 1
    assert sembrar_verificacion(preparado).postulaciones == 0  # idempotente
    [d] = cliente_verificado.get("/api/encuestas/tendencia").json()["candidato_contra_partido"]
    assert (d["contra"], d["partido"]) == ("postulacion", "partido_x")
    assert d["supera_margen"] is (abs(Decimal(d["diferencia"])) > Decimal(base.ENCUESTA["margen_error"]))
