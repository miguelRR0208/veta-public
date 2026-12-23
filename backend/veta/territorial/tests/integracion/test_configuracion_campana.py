"""Integración (PostGIS real): configuración electoral por campaña (UI-02 en el panel; RF-G-05; ADR-024,
ADR-027; E4, commit 1). Usa las elecciones sintéticas de `test_electoral_oro` (ayuntamientos 2021 y 2024).

Comprueba: un cambio crea una sola versión con su bitácora y su evento; guardar lo mismo no crea nada; los
pesos que no suman 100 no se guardan; el comando por omisión llena lo que falta y avisa lo que no está
cargado; y una campaña no ve la configuración de otra (RT-05).
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from veta.plataforma.aplicacion.configuracion import EVENTO_CONFIGURACION
from veta.plataforma.aplicacion.seguridad import con_contexto
from veta.territorial.adaptadores.orm.campana import EleccionReferencia
from veta.territorial.adaptadores.orm.electoral import Eleccion, Partido
from veta.territorial.tests.integracion.test_electoral_oro import _actas, _consolidar, base  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)

URL = "admin:territorial_eleccionreferencia_configuracion"
# territorial no importa los adaptadores de plataforma (import-linter): modelos por el registro de Django y la
# llave de sesión de la campaña activa por su valor (plataforma/adaptadores/web/middleware.py).
CLAVE_SESION_CAMPANA = "campana_activa_id"
ParametrosCampana = apps.get_model("plataforma", "ParametrosCampana")
BitacoraOrm = apps.get_model("plataforma", "BitacoraOrm")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")


@pytest.fixture
def elecciones(base: dict[str, int]) -> list[int]:  # noqa: F811
    _consolidar(base["ieez"], _actas())
    return list(Eleccion.objects.order_by("anio").values_list("pk", flat=True))


@pytest.fixture
def activa(elecciones: list[int], cliente_verificado: Client, operador: Any, crear_campana: Any) -> Any:
    campana = crear_campana("Campaña A", miembros=(operador[0],))
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    return campana


def _formulario(cliente: Client) -> dict[str, Any]:
    """Los valores iniciales del formulario tal como los muestra la página."""
    respuesta = cliente.get(reverse(URL))
    assert respuesta.status_code == 200
    formulario = respuesta.context["formulario"]
    datos: dict[str, Any] = {}
    for nombre, campo in formulario.fields.items():
        valor = formulario.initial.get(nombre, campo.initial)
        if valor is not None:
            datos[nombre] = valor
    return datos


def _versiones(campana_id: int) -> list[int]:
    with con_contexto(None, [campana_id]):
        return list(ParametrosCampana.objects.filter(campana_id=campana_id).values_list("pk", flat=True))


def test_cambiar_el_margen_crea_una_sola_version_con_bitacora_y_evento(
    activa: Any, cliente_verificado: Client
) -> None:
    datos = _formulario(cliente_verificado)
    cliente_verificado.post(reverse(URL), datos)  # primera vez: guarda los valores por defecto
    antes = _versiones(activa.pk)
    datos["margen_disputa"] = Decimal(datos["margen_disputa"]) + 1
    r = cliente_verificado.post(reverse(URL), datos)
    assert r.status_code == 302
    nuevas = sorted(set(_versiones(activa.pk)) - set(antes))
    assert len(nuevas) == 1
    with con_contexto(None, [activa.pk]):
        fila = ParametrosCampana.objects.get(pk=nuevas[0])
        assert fila.margen_disputa == datos["margen_disputa"]
        entrada = BitacoraOrm.objects.get(objeto_tipo="campana.parametros", objeto_id=nuevas[0])
        assert entrada.detalle is not None and "margen_disputa" in entrada.detalle["cambios"]
    eventos = OutboxOrm.objects.filter(evento=EVENTO_CONFIGURACION, carga__parametros_id=nuevas[0])
    assert eventos.count() == 1

    # Guardar lo mismo otra vez no crea versión ni evento.
    cliente_verificado.post(reverse(URL), datos)
    assert sorted(_versiones(activa.pk)) == sorted([*antes, *nuevas])


def test_referencias_que_suman_100_se_guardan_y_las_demas_no(
    activa: Any, elecciones: list[int], cliente_verificado: Client
) -> None:
    assert len(elecciones) >= 2
    datos = _formulario(cliente_verificado)
    datos[f"referencia_{elecciones[0]}"] = 60
    datos[f"referencia_{elecciones[1]}"] = 30
    r = cliente_verificado.post(reverse(URL), datos)
    assert r.status_code == 200 and "sumar 100" in r.content.decode()
    with con_contexto(None, [activa.pk]):
        assert not EleccionReferencia.objects.exists()

    datos[f"referencia_{elecciones[1]}"] = 100 - datos[f"referencia_{elecciones[0]}"]
    assert cliente_verificado.post(reverse(URL), datos).status_code == 302
    with con_contexto(None, [activa.pk]):
        guardadas = dict(EleccionReferencia.objects.values_list("eleccion_id", "peso"))
    assert guardadas == {e: Decimal(datos[f"referencia_{e}"]) for e in elecciones[:2]}
    # C-29: el formulario vuelve a mostrar los pesos guardados como se capturaron (40, no 4E+1).
    pagina = cliente_verificado.get(reverse(URL)).content.decode()
    assert "E+" not in pagina
    assert f'name="referencia_{elecciones[1]}" value="{datos[f"referencia_{elecciones[1]}"]}"' in pagina
    # C-29: el formulario vuelve a mostrar los pesos guardados como se capturaron (40, no 4E+1).
    pagina = cliente_verificado.get(reverse(URL)).content.decode()
    assert "E+" not in pagina
    assert f'name="referencia_{elecciones[1]}" value="{datos[f"referencia_{elecciones[1]}"]}"' in pagina


def test_el_comando_llena_por_omision_y_avisa_lo_que_falta(
    elecciones: list[int], crear_campana: Any, tmp_path: Path, capsys: Any
) -> None:
    campana = crear_campana("Campaña A")
    anios = sorted(Eleccion.objects.values_list("cargo_id", "anio"))
    pesos = [Decimal(70), Decimal(30)]
    archivo = tmp_path / "omision.csv"
    filas = [f"referencia,{c}:{a},{p}" for (c, a), p in zip(anios, pesos, strict=False)]
    filas.append("necesidad,I-QUE-NO-EXISTE,")
    archivo.write_text("tipo,clave,peso\n" + "\n".join(filas) + "\n", encoding="utf-8")
    call_command("configurar_campana", campana.pk, "--archivo", str(archivo))
    salida = capsys.readouterr().out
    assert "I-QUE-NO-EXISTE" in salida
    with con_contexto(None, [campana.pk]):
        guardadas = sorted(EleccionReferencia.objects.values_list("peso", flat=True))
        assert guardadas == sorted(pesos)
        assert ParametrosCampana.objects.filter(campana_id=campana.pk).count() == 1


def test_una_campana_no_ve_la_configuracion_de_otra(elecciones: list[int], crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    b = crear_campana("Campaña B", anio=2030)
    eleccion = Eleccion.objects.order_by("anio").first()
    assert eleccion is not None
    with con_contexto(None, [a.pk]):
        EleccionReferencia.objects.create(campana_id=a.pk, eleccion=eleccion, peso=100)
        ParametrosCampana.objects.create(
            campana_id=a.pk,
            margen_disputa=5,
            peso_oportunidad=40,
            peso_electoral=25,
            peso_necesidad=20,
            peso_atencion=15,
            valor_segmento={},
            valor_atencion={},
            reparto_combinaciones="proporcional",
            ventana_atencion_dias=90,
            temas_afinidad=3,
            umbral_debilidad=0,
            lugares_extremos=3,
            percentil_cambio=90,
        )
    with con_contexto(None, [b.pk]):
        assert not EleccionReferencia.objects.exists()
        assert not ParametrosCampana.objects.exists()


def test_los_parametros_de_la_conversacion_se_cambian_en_ui02(
    activa: Any, cliente_verificado: Client
) -> None:
    """E9, sesión 1 (ADR-019, RF-G-05): umbral de la alerta y temas excluidos de «tema vacío», sin
    programar."""
    datos = _formulario(cliente_verificado)
    assert datos["temas_excluidos_vacio"]  # se muestran los de la campaña (por omisión, tres)
    cliente_verificado.post(reverse(URL), datos)
    nuevo_umbral = Decimal(datos["umbral_alerta"]) + Decimal("0.5")
    datos.update(umbral_alerta=nuevo_umbral, temas_excluidos_vacio=" seguridad , agua,")
    assert cliente_verificado.post(reverse(URL), datos).status_code == 302
    with con_contexto(None, [activa.pk]):
        fila = ParametrosCampana.objects.filter(campana_id=activa.pk).order_by("-pk").first()
        assert fila is not None
        assert fila.umbral_alerta == nuevo_umbral
        assert fila.temas_excluidos_vacio == ["agua", "seguridad"]


def test_los_parametros_de_gira_y_demanda_se_cambian_en_ui02(activa: Any, cliente_verificado: Client) -> None:
    """E11, sesión 2: peso de las quejas publicadas, prioritarios y periodo y mínimo de la demanda. La
    bitácora escribe los enteros sin notación científica (antes salía 4E+1)."""
    datos = _formulario(cliente_verificado)
    assert (datos["prioritarios_n"], datos["meses_demanda"], datos["minimo_documentos_dolor"]) == (10, 12, 3)
    assert Decimal(datos["peso_quejas"]) == 0
    cliente_verificado.post(reverse(URL), datos)
    # Los pesos suman 100: se pasan 10 puntos de oportunidad a las quejas.
    datos.update(
        peso_oportunidad=Decimal(datos["peso_oportunidad"]) - 10, peso_quejas=Decimal("10"),
        prioritarios_n=15, meses_demanda=6, minimo_documentos_dolor=2,
    )  # fmt: skip
    r = cliente_verificado.post(reverse(URL), datos)
    assert r.status_code == 302, r.content.decode()[-1500:]
    with con_contexto(None, [activa.pk]):
        fila = ParametrosCampana.objects.filter(campana_id=activa.pk).order_by("-pk").first()
        assert fila is not None
        assert (fila.peso_quejas, fila.prioritarios_n, fila.meses_demanda, fila.minimo_documentos_dolor) == (
            Decimal("10"), 15, 6, 2,
        )  # fmt: skip
        entrada = BitacoraOrm.objects.get(objeto_tipo="campana.parametros", objeto_id=fila.pk)
    cambios = entrada.detalle["cambios"]
    assert cambios["peso_quejas"] == {"antes": "0", "despues": "10"}
    assert "E+" not in str(cambios)


# --- Aviso de partidos sin ligar (7 dic 2026) ---

Actor = apps.get_model("plataforma", "Actor")


def _avisos(cliente: Client) -> list[str]:
    respuesta = cliente.get(reverse(URL))
    assert respuesta.status_code == 200
    return [str(m) for m in respuesta.context["messages"]]


def _activar(cliente: Client, campana: Any) -> None:
    sesion = cliente.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()


def test_avisa_si_el_partido_de_la_campana_no_tiene_partidos_ligados(
    cliente_verificado: Client, operador: Any, crear_campana: Any
) -> None:
    actor = Actor.objects.create(clave="pq", nombre="Partido Q", tipo_id="partido_coalicion")
    campana = crear_campana("Campaña Q", miembros=(operador[0],), partido_actor=actor)
    _activar(cliente_verificado, campana)
    assert any("no está ligado" in aviso for aviso in _avisos(cliente_verificado))


def test_no_avisa_si_el_recalculo_lo_ligara_por_clave(
    cliente_verificado: Client, operador: Any, crear_campana: Any
) -> None:
    actor = Actor.objects.create(clave="pq", nombre="Partido Q", tipo_id="partido_coalicion")
    Partido.objects.create(clave="pq", nombre="PQ")
    campana = crear_campana("Campaña Q", miembros=(operador[0],), partido_actor=actor)
    _activar(cliente_verificado, campana)
    assert not any("ligado" in aviso for aviso in _avisos(cliente_verificado))
    assert Partido.objects.get(clave="pq").actor_id is None  # la página solo avisa, no escribe
