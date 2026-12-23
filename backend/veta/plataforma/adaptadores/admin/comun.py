"""Piezas comunes del panel de plataforma."""

from typing import Any, cast

from django import forms
from django.http import HttpRequest


def campo_modelo(formulario: forms.BaseForm, nombre: str) -> "forms.ModelChoiceField[Any]":
    """El campo de relación de un formulario, tipado para poder acotar su `queryset`."""
    return cast("forms.ModelChoiceField[Any]", formulario.fields[nombre])


def es_la_activa(request: HttpRequest, obj: Any) -> bool:
    """Solo la campaña activa de la sesión se puede editar: la seguridad por fila impide escribir en otra."""
    return obj is not None and obj.pk in getattr(request, "campanas_contexto", [])
