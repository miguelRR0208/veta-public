"""Transversal (PostGIS real): motor de hallazgos de E5, sesión 1.

Datos sintéticos (nada de personas ni cifras reales): los tres municipios y dos indicadores de
`datos_sinteticos` y un paquete del discurso mínimo. Cubre los criterios de aceptación de la sesión:

- toda regla deja borradores con origen `regla`, al menos una evidencia y su base de cálculo;
- cada número de la oración sale de su evidencia (los valores de la oración son los de las filas citadas);
- correr de nuevo no duplica; un valor nuevo reemplaza con rastro; lo que ya no se sostiene caduca;
- la base impide pasar a `revisado` un hallazgo sin evidencia;
- la tarea de caducidad marca lo vencido, publica `hallazgo.caducado` y deja un aviso;
- los suscriptores y la tarea nocturna corren en las campañas que corresponde.
"""

import io
from datetime import date, timedelta
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction

from veta.compartido.eventos import EventoDominio
from veta.entorno.tests.integracion.test_importacion_discurso import _af, _miembros, _version
from veta.entorno.tests.integracion.test_importacion_discurso import conjunto as conjunto
from veta.hallazgos.adaptadores.orm.hallazgo import Hallazgo, HallazgoEvidencia
from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
from veta.hallazgos.adaptadores.tareas import motor as tareas
from veta.hallazgos.aplicacion.motor import DATOS, DISCURSO, correr_reglas
from veta.hallazgos.dominio.hallazgo import numeros_sin_sustento
from veta.hallazgos.dominio.motor import cifra
from veta.plataforma.adaptadores.orm.campana import CampanaActor
from veta.plataforma.adaptadores.orm.operacion import AvisoOrm, OutboxOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.plataforma.aplicacion import configuracion, operacion
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.tests.integracion.datos_sinteticos import INDICADORES, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)

HOY = date(2026, 11, 5)
Indicador = apps.get_model("territorial", "Indicador")
IndicadorNecesidad = apps.get_model("territorial", "IndicadorNecesidad")
Actor = apps.get_model("plataforma", "Actor")


def _en(campana_id: int, usuario: int | None = None) -> Any:
    return contexto_seguridad(usuario, [campana_id])


def _lectura() -> list[dict[str, Any]]:
    with connection.cursor() as c:
        c.execute(
            "SELECT it.valor_id, i.clave, it.cvegeo, it.lugar_estatal, it.total_lugares, it.marcas "
            "FROM lectura.indicador_territorio it JOIN oro.indicador i ON i.id = it.indicador_id "
            "WHERE it.nivel = 'municipio'"
        )
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, fila, strict=True)) for fila in c.fetchall()]


def _extremos_esperados(lugares: int) -> dict[str, set[str]]:
    """Desde la vista: municipios en los primeros y últimos lugares, sin precisión baja."""
    esperados: dict[str, set[str]] = {}
    filas = [f for f in _lectura() if "precision_baja" not in (f["marcas"] or [])]
    for clave in INDICADORES:
        propias = [f for f in filas if f["clave"] == clave]
        total = max((f["total_lugares"] for f in _lectura() if f["clave"] == clave), default=0)
        primeros = {f["cvegeo"] for f in propias if f["lugar_estatal"] <= lugares}
        ultimos = {f["cvegeo"] for f in propias if f["lugar_estatal"] > total - lugares} - primeros
        for lado, munis in (("primeros", primeros), ("ultimos", ultimos)):
            if munis:
                esperados[f"extremo_estatal:{clave}:{lado}"] = munis
    return esperados


@pytest.fixture
def datos(crear_campana: Any, crear_usuario: Any) -> tuple[Any, Any, int]:
    version = sembrar_lectura()
    usuario = crear_usuario("operador-a")
    a = crear_campana("Campaña A", miembros=(usuario,))
    with _en(a.pk, usuario.pk):
        for clave in INDICADORES:
            IndicadorNecesidad.objects.create(campana=a, indicador=Indicador.objects.get(clave=clave))
        configuracion.cambiar_parametros(a.pk, {"lugares_extremos": 1}, usuario_id=usuario.pk)
    return a, usuario, version


def _correr(campana_id: int, *familias: str, hoy: date = HOY) -> Any:
    with _en(campana_id), transaction.atomic():
        return correr_reglas(campana_id, repo=RepositorioMotorOrm(), hoy=hoy, familias=familias)


def _vigentes(campana_id: int) -> dict[str, Hallazgo]:
    with _en(campana_id):
        return {
            h.clave_regla: h
            for h in Hallazgo.objects.filter(origen_id="regla", caducado_en__isnull=True)
            if h.clave_regla
        }


# --- reglas de datos


def test_reglas_de_datos_dejan_borradores_con_evidencia_y_numeros_de_su_evidencia(
    datos: tuple[Any, Any, int],
) -> None:
    a, _, _ = datos
    r = _correr(a.pk, DATOS)
    esperados = _extremos_esperados(1)
    assert r is not None and r.creados == len(esperados) > 0
    hallazgos = _vigentes(a.pk)
    assert set(hallazgos) == set(esperados)
    with _en(a.pk):
        for clave, h in hallazgos.items():
            assert (h.estado_id, h.origen_id, h.regla, h.tipo_id) == (
                "borrador",
                "regla",
                "extremo_estatal",
                "extremo_estatal",
            )
            assert h.hallazgo_id.startswith("r-") and h.base_calculo and h.caducidad > h.fecha
            assert set(h.municipios.values_list("cvegeo", flat=True)) == esperados[clave]
            evidencia = list(HallazgoEvidencia.objects.filter(hallazgo=h))
            assert evidencia and {e.tipo_evidencia_id for e in evidencia} == {"indicador_valor"}
            citados = IndicadorValor.objects.filter(pk__in=[e.referencia_id for e in evidencia])
            # Los valores de la oración son exactamente las cifras de las filas citadas.
            valores: dict[str, str] = h.valores or {}
            de_la_oracion = {v for k, v in valores.items() if k.endswith(".valor") or k == "estatal"}
            assert de_la_oracion == {cifra(v.valor) for v in citados if v.valor is not None}
            assert numeros_sin_sustento(h.oracion, valores) == []


def test_correr_otra_vez_no_duplica_y_un_valor_nuevo_reemplaza_con_rastro(
    datos: tuple[Any, Any, int],
) -> None:
    a, _, _ = datos
    _correr(a.pk, DATOS)
    antes = _vigentes(a.pk)
    r = _correr(a.pk, DATOS)
    assert r is not None and (r.creados, r.reemplazados, r.sin_sustento) == (0, 0, 0)

    # Un municipio de los primeros lugares cambia de cifra (sigue primero): la oración cambia.
    clave = next(iter(sorted(antes)))
    viejo = antes[clave]
    with _en(a.pk):
        ref = list(HallazgoEvidencia.objects.filter(hallazgo=viejo).values_list("referencia_id", flat=True))
    valor = IndicadorValor.objects.filter(pk__in=ref, territorio__nivel_id="municipio").first()
    assert valor is not None and valor.valor is not None
    IndicadorValor.objects.filter(pk=valor.pk).update(valor=valor.valor + 1)
    refrescar_lectura()
    r = _correr(a.pk, DATOS)
    assert r is not None and r.reemplazados >= 1
    nuevo = _vigentes(a.pk)[clave]
    with _en(a.pk):
        viejo.refresh_from_db()
    assert nuevo.reemplaza_id == viejo.pk and nuevo.pk != viejo.pk
    assert (viejo.motivo_caducidad, viejo.caducado_en is not None) == ("reemplazado", True)


def test_lo_que_ya_no_se_sostiene_caduca(datos: tuple[Any, Any, int]) -> None:
    a, _, _ = datos
    _correr(a.pk, DATOS)
    antes = _vigentes(a.pk)
    with _en(a.pk):
        IndicadorNecesidad.objects.filter(campana=a).delete()
    r = _correr(a.pk, DATOS)
    assert r is not None and r.sin_sustento == len(antes)
    assert _vigentes(a.pk) == {}
    with _en(a.pk):
        motivos = set(
            Hallazgo.objects.filter(pk__in=[h.pk for h in antes.values()]).values_list(
                "motivo_caducidad", flat=True
            )
        )
    assert motivos == {"sin_sustento"}


# --- revisión (R7)


def test_la_base_no_deja_pasar_a_revisado_sin_evidencia(datos: tuple[Any, Any, int]) -> None:
    a, _, _ = datos
    _correr(a.pk, DATOS)
    con_evidencia = next(iter(_vigentes(a.pk).values()))
    with _en(a.pk):
        sin = Hallazgo.objects.create(
            campana=a,
            hallazgo_id="p-0001",
            fecha=HOY,
            oracion="Nota sin evidencia",
            tipo_id="riesgo",
            confianza_id="baja",
            caducidad=HOY + timedelta(days=1),
            origen_id="persona",
        )
        with pytest.raises(IntegrityError, match="sin evidencia"), transaction.atomic():
            Hallazgo.objects.filter(pk=sin.pk).update(estado_id="revisado")
        Hallazgo.objects.filter(pk=con_evidencia.pk).update(estado_id="revisado")
        assert Hallazgo.objects.get(pk=con_evidencia.pk).estado_id == "revisado"


# --- caducidad


def test_la_tarea_de_las_4_30_ya_no_caduca_por_fecha(datos: tuple[Any, Any, int]) -> None:
    """8 dic 2026: la bandeja ordena por antigüedad; la tarea programada (con su nombre anterior) vigila los
    hallazgos sin regla y no toca los de regla aunque haya pasado su fecha."""
    a, _, _ = datos
    _correr(a.pk, DATOS)
    vigentes = _vigentes(a.pk)
    vence = max(h.caducidad for h in vigentes.values())
    assert tareas.caducar_todas(hoy=vence) == {a.pk: []}
    assert set(_vigentes(a.pk)) == set(vigentes)
    with _en(a.pk):
        assert not AvisoOrm.objects.filter(campana_id=a.pk, tipo_id="hallazgo_caducado").exists()
    assert not OutboxOrm.objects.filter(evento="hallazgo.caducado").exists()


# --- suscriptores y tarea nocturna


def test_indicadores_nuevos_corren_las_reglas_en_las_campanas_de_quien_subio(
    datos: tuple[Any, Any, int], crear_campana: Any, crear_usuario: Any, monkeypatch: Any
) -> None:
    a, usuario, version = datos
    otra = crear_campana("Campaña B", anio=2030, miembros=(crear_usuario("operador-b"),))
    evento = EventoDominio("oro.indicadores_actualizados", {"version_id": version}, f"v:{version}")
    tareas.al_actualizar_indicadores(evento)  # versión del sistema: no hay usuario, no corre nada
    assert _vigentes(a.pk) == {}
    # bronce.version es inmutable: se simula que la subió el operador de la campaña A.
    monkeypatch.setattr(
        tareas.paquetes, "usuario_que_registro", lambda v: usuario.pk if v == version else None
    )
    tareas.al_actualizar_indicadores(evento)
    assert set(_vigentes(a.pk)) == set(_extremos_esperados(1))
    assert _vigentes(otra.pk) == {}
    with _en(a.pk):
        assert AvisoOrm.objects.filter(campana_id=a.pk, tipo_id="hallazgos_generados").count() == 1


def test_la_tarea_nocturna_corre_todas_las_campanas_activas_con_miembro(
    datos: tuple[Any, Any, int], crear_campana: Any
) -> None:
    a, _, _ = datos
    sin_miembros = crear_campana("Campaña sin miembros", anio=2030)
    assert tareas.correr_todas(hoy=HOY) == [a.pk]
    assert set(_vigentes(a.pk)) == set(_extremos_esperados(1))
    assert _vigentes(sin_miembros.pk) == {}


# --- reglas del discurso con un paquete sintético

AFIRMACIONES = [
    _af(1),
    _af(2, "d-2", localizador="00:00:10"),
    _af(3, localizador="§2"),
    _af(4, tema="campo"),
    _af(5, "d-2", actor="actor_b", tema="campo", localizador="00:00:10"),
]
PROPUESTAS = [
    {
        "propuesta_id": f"prop-{actor}",
        "actor_id": actor,
        "tema": "campo",
        "ambito": "Campo",
        "descripcion_corta": "Propuesta sintética",
        "concrecion": "propuesta",
        "primera_mencion": "2026-10-01",
        "ultima_mencion": "2026-10-01",
        "num_menciones": "1",
        "afirmaciones": afirmacion,
        "municipios_clave": "32010",
        "notas": "",
    }
    for actor, afirmacion in (("actor_a", "lote_001-004"), ("actor_b", "lote_001-005"))
]
CIFRAS = [
    {
        "cifra_id": f"cif-00{n}",
        "afirmacion_id": f"lote_001-00{n}",
        "actor_id": "actor_a",
        "fecha": "2026-10-01",
        "indicador": "presas",
        "valor": valor,
        "unidad": "presas",
        "periodo_referido": "",
        "fuente_que_cita": "",
        "fuente_oficial_comparable": "",
        "valor_oficial": "",
        "estado": "inconsistente_consigo_mismo",
        "notas": "",
    }
    for n, valor in ((1, "10"), (2, "12"))
]
TEMAS_CON_AMBITO = {"agua", "campo"}  # los de `temas_ambitos.csv` del paquete sintético


def _discurso_esperado(minimo: int) -> set[str]:
    claves: set[str] = set()
    con_propuesta = {p["tema"] for p in PROPUESTAS}
    for tema in {f["tema"] for f in AFIRMACIONES}:
        del_tema = [f for f in AFIRMACIONES if f["tema"] == tema]
        actores = {f["actor"] for f in del_tema}
        if tema in TEMAS_CON_AMBITO and tema not in con_propuesta:
            claves.add(f"tema_vacio:{tema}")
        if len(actores) == 1 and len(del_tema) >= minimo:
            claves.add(f"tema_exclusivo:{tema}")
        if {p["actor_id"] for p in PROPUESTAS if p["tema"] == tema} >= {"actor_a", "actor_b"}:
            claves.add(f"tema_disputado:{tema}")
    return claves


@pytest.fixture
def discurso(conjunto: Any, settings: Any, crear_campana: Any, crear_usuario: Any) -> tuple[Any, Any, int]:
    miembros = _miembros(afirmaciones=AFIRMACIONES, propuestas=PROPUESTAS, cifras_citadas=CIFRAS)
    usuario = crear_usuario("operador-d")  # sube el paquete; su campaña aún no existe al importarlo
    version = _version(conjunto, settings, miembros, obtenido_por=f"usuario:{usuario.pk}")
    with transaction.atomic():
        operacion.publicar(
            EventoDominio("fuente.version_cargada", {"version_id": version, "conjunto_id": conjunto.pk}, "v")
        )
    for _ in range(6):
        if despachar_outbox().entregados == 0:
            break
    candidato, rival = (Actor.objects.get(clave=c) for c in ("actor_a", "actor_b"))
    a = crear_campana("Campaña D", miembros=(usuario,), candidato_actor_id=candidato.pk)
    with _en(a.pk):
        CampanaActor.objects.create(campana=a, actor=rival, rol_id="rival")
    return a, usuario, version


def test_reglas_del_discurso_con_su_evidencia_y_su_base(discurso: tuple[Any, Any, int]) -> None:
    a, _, _ = discurso
    minimo = configuracion.Parametros().minimo_afirmaciones_tema
    actor_a = Actor.objects.get(clave="actor_a")
    r = _correr(a.pk, DISCURSO)
    hallazgos = _vigentes(a.pk)
    esperadas = _discurso_esperado(minimo) | {f"inconsistencia:{actor_a.pk}:presas"}
    assert r is not None and set(hallazgos) == esperadas
    with _en(a.pk):
        for h in hallazgos.values():
            assert h.estado_id == "borrador" and h.origen_id == "regla" and h.base_calculo
            assert numeros_sin_sustento(h.oracion, h.valores or {}) == []
            claves = set(HallazgoEvidencia.objects.filter(hallazgo=h).values_list("clave", flat=True))
            assert claves
            if h.tipo_id == "tema_disputado":
                assert claves == {p["propuesta_id"] for p in PROPUESTAS}
            elif h.tipo_id == "inconsistencia":
                assert claves == {c["cifra_id"] for c in CIFRAS}
            else:
                tema = (h.clave_regla or "").split(":")[1]
                assert claves == {f["afirmacion_id"] for f in AFIRMACIONES if f["tema"] == tema}
            if h.tipo_id != "inconsistencia":
                assert h.comparable is False and h.confianza_id == "baja"  # dos documentos < 20


def test_el_paquete_del_discurso_corre_las_reglas_de_quien_lo_subio(discurso: tuple[Any, Any, int]) -> None:
    a, usuario, version = discurso
    evento = EventoDominio(
        "discurso.documentos_importados", {"version_id": version, "estado": "procesada"}, "d"
    )
    with _en(a.pk, usuario.pk):
        configuracion.cambiar_parametros(a.pk, {"ventana_discurso_dias": 36500}, usuario_id=usuario.pk)
    tareas.al_importar_discurso(evento)
    assert any(k.startswith("tema_") for k in _vigentes(a.pk))
    detenida = EventoDominio(
        "discurso.documentos_importados", {"version_id": version, "estado": "detenida"}, "x"
    )
    tareas.al_importar_discurso(detenida)  # una carga detenida no corre nada (ni falla)


def test_el_comando_corre_las_reglas_de_una_campana(discurso: tuple[Any, Any, int]) -> None:
    from django.core.management import call_command

    a, _, _ = discurso
    salida = io.StringIO()
    call_command("correr_reglas", f"--campana={a.pk}", "--hoy=2026-11-05", stdout=salida)
    assert "creados" in salida.getvalue() and _vigentes(a.pk)
