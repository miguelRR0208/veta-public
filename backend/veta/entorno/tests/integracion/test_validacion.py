# ruff: noqa: F811  (los fixtures se importan de test_captura)
"""Validación de afirmaciones (UI-11, RF-G-05; E10 sesión 5) contra PostGIS: valores propuestos y
verificación. Textos sintéticos."""

from typing import Any

import pytest
from django.db import transaction
from django.test import Client
from django.urls import reverse

from veta.entorno.adaptadores.orm.discurso import (
    Afirmacion,
    AfirmacionActorMencionado,
    AfirmacionBlanco,
    Blanco,
    TemaDiscurso,
)
from veta.entorno.adaptadores.orm.recoleccion import ValorPropuesto
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.orm.repositorio_validacion import RepositorioValidacionOrm
from veta.entorno.aplicacion import captura as casos
from veta.entorno.aplicacion import validacion
from veta.entorno.dominio.captura import EntradaAfirmacion
from veta.entorno.tests.integracion.test_captura import (  # noqa: F401
    P1,
    _armar,
    _catalogo_municipal,
    _eventos,
    _pieza,
    _vistas_vacias,
    base,
    parametros,
)

pytestmark = pytest.mark.django_db(transaction=True)
LOTE = "prensa-2026-0001"


def _capturar(**cambios: Any) -> str:
    datos: dict[str, Any] = {
        "actor": "candidato_a",
        "localizador": "§1",
        "forma": "parafrasis",
        "texto": "construirá una presa",
        "tema": "agua",
        "subtema": "",
        "tipo": "propuesta",
        "concrecion": "propuesta",
        "hablante_confianza": None,
        "municipios": (),
        "actores_mencionados": (),
        "blancos": (),
        "datos_citados": "",
        "notas": "",
        **cambios,
    }
    with transaction.atomic():
        a = casos.guardar_afirmacion(
            RepositorioCapturaOrm(), parametros(), LOTE, "p-1", EntradaAfirmacion(**datos), usuario_id=None
        )
    return a.afirmacion_id


def _resolver(pk: int, decision: validacion.Decision) -> str:
    with transaction.atomic():
        return validacion.resolver_valor(RepositorioValidacionOrm(), pk, decision, usuario_id=None)


def _valor(afirmacion_id: str, campo: str) -> ValorPropuesto:
    return ValorPropuesto.objects.get(afirmacion__afirmacion_id=afirmacion_id, campo=campo)


def test_tema_propuesto_nuevo_o_asignado(base: dict[str, Any]) -> None:
    _pieza(base, "p-1", [P1])
    _armar()
    uno = _capturar(tema="Minería")
    dos = _capturar(tema="Agua potable")
    assert Afirmacion.objects.get(afirmacion_id=uno).tema.clave == "por_clasificar"
    with pytest.raises(validacion.ErrorValidacion):
        _resolver(_valor(uno, "tema").pk, validacion.Decision(validacion.RECHAZAR))
    antes = len(_eventos("discurso.afirmacion_aprobada"))
    assert (
        _resolver(_valor(uno, "tema").pk, validacion.Decision(validacion.NUEVO, ambito="Agua")) == "aceptado"
    )
    nuevo = TemaDiscurso.objects.get(clave="mineria")
    assert (nuevo.descripcion, nuevo.ambito) == ("Minería", "Agua")
    assert Afirmacion.objects.get(afirmacion_id=uno).tema == nuevo
    assert len(_eventos("discurso.afirmacion_aprobada")) == antes + 1
    estado = _resolver(_valor(dos, "tema").pk, validacion.Decision(validacion.EXISTENTE, clave="agua"))
    assert estado == "rechazado" and Afirmacion.objects.get(afirmacion_id=dos).tema.clave == "agua"
    with pytest.raises(validacion.ErrorValidacion, match="ya se resolvió"):
        _resolver(_valor(dos, "tema").pk, validacion.Decision(validacion.EXISTENTE, clave="agua"))


def test_blanco_y_actor_mencionado_propuestos(base: dict[str, Any]) -> None:
    _pieza(base, "p-1", [P1])
    _armar()
    a = _capturar(blancos=("Sindicato minero",), actores_mencionados=("Alguien Nuevo",))
    blanco, actor = _valor(a, "blanco"), _valor(a, "actor_mencionado")
    with pytest.raises(validacion.ErrorValidacion):
        _resolver(blanco.pk, validacion.Decision(validacion.NUEVO))  # falta el tipo
    _resolver(blanco.pk, validacion.Decision(validacion.NUEVO, tipo_blanco="otro"))
    assert AfirmacionBlanco.objects.filter(
        afirmacion__afirmacion_id=a, blanco__clave="sindicato_minero"
    ).exists()
    assert Blanco.objects.get(clave="sindicato_minero").tipo_id == "otro"
    with pytest.raises(validacion.ErrorValidacion, match="catálogo de actores"):
        _resolver(actor.pk, validacion.Decision(validacion.NUEVO))
    _resolver(actor.pk, validacion.Decision(validacion.EXISTENTE, clave="rival_a"))
    assert AfirmacionActorMencionado.objects.filter(
        afirmacion__afirmacion_id=a, actor__clave="rival_a"
    ).exists()


def test_verificacion_solo_cambia_lo_de_veta(base: dict[str, Any]) -> None:
    _pieza(base, "p-1", [P1])
    _armar()
    a = _capturar()
    with transaction.atomic():
        cambiadas, omitidas = validacion.marcar_verificacion(
            RepositorioValidacionOrm(), [a, "lote_prototipo-001"], "verificado", usuario_id=None
        )
    assert (cambiadas, omitidas) == (1, 1)
    assert Afirmacion.objects.get(afirmacion_id=a).estado_verificacion_id == "verificado"
    with pytest.raises(validacion.ErrorValidacion):
        validacion.marcar_verificacion(RepositorioValidacionOrm(), [a], "inventado", usuario_id=None)


def test_panel_de_validacion(base: dict[str, Any], cliente_verificado: Client) -> None:
    _pieza(base, "p-1", [P1])
    _armar()
    a = _capturar(tema="Minería")
    lista = reverse("admin:entorno_valorpropuesto_changelist")
    pagina = cliente_verificado.get(lista)
    assert pagina.status_code == 200 and "Minería" in pagina.content.decode()
    valor = _valor(a, "tema")
    resolver = reverse("admin:entorno_valor_resolver", args=[valor.pk])
    assert cliente_verificado.get(resolver).status_code == 200
    r = cliente_verificado.post(resolver, {"accion": "existente", "existente": "agua"})
    assert r.status_code == 302
    valor.refresh_from_db()
    assert valor.estado_id == "rechazado"
    afirmaciones = reverse("admin:entorno_afirmacion_changelist")
    assert cliente_verificado.get(afirmaciones + "?origen=veta&revision=por_clasificar").status_code == 200
    pk = Afirmacion.objects.get(afirmacion_id=a).pk
    r = cliente_verificado.post(afirmaciones, {"action": "marcar_verificada", "_selected_action": [pk]})
    assert r.status_code == 302
    assert Afirmacion.objects.get(pk=pk).estado_verificacion_id == "verificado"
