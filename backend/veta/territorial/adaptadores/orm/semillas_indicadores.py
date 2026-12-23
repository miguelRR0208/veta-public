"""Siembra idempotente de ámbitos, temas, indicadores y metodologías desde backend/catalogos (IC-14).

Solo columnas técnicas: nombre y definición de cada variable son los del diccionario oficial de la fuente.
Lo que es de una campaña (qué ámbitos ve y en qué orden, qué indicadores colorean el mapa) vive en
`campana`, nunca aquí. Un registro que sale del CSV no se borra: se corrige en el CSV.
"""

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import models, transaction

from veta.ingesta.aplicacion.consultas import LectorConfigurado
from veta.territorial.dominio.indicadores import validar_indicador

from .indicadores import Ambito, Indicador, Metodologia, Tema

_CATALOGOS = Path(settings.BASE_DIR) / "catalogos"
COLUMNAS: dict[str, tuple[str, ...]] = {
    "ambitos": ("clave", "nombre", "orden", "es_contexto"),
    "temas": ("ambito", "clave", "nombre"),
    "indicadores": (
        "clave",
        "clave_catalogo",
        "ambito",
        "tema",
        "nombre",
        "definicion",
        "unidad",
        "formula",
        "denominador",
        "sentido",
        "nivel_minimo",
        "solo_estatal",
        "fuente",
        "conjunto",
        "variables_origen",
        "frecuencia",
        "es_derivado",
        "etiquetas",
    ),
    "metodologias": ("indicador", "version", "vigente_desde", "ruptura", "nota"),
}
RUTAS = {nombre: _CATALOGOS / f"{nombre}.csv" for nombre in COLUMNAS}


@dataclass(frozen=True)
class ResultadoCarga:
    creados: int
    actualizados: int


def leer(nombre: str, ruta: Path | None = None) -> list[dict[str, str]]:
    ruta = ruta or RUTAS[nombre]
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if tuple(lector.fieldnames or ()) != COLUMNAS[nombre]:
            raise ValueError(f"{ruta.name}: las columnas deben ser exactamente {', '.join(COLUMNAS[nombre])}")
        return [{k: (v or "").strip() for k, v in fila.items()} for fila in lector]


def _booleano(valor: str) -> bool:
    if valor not in ("true", "false"):
        raise ValueError(f"«{valor}» debe ser true o false")
    return valor == "true"


def _lista(valor: str) -> list[str] | None:
    partes = [p.strip() for p in valor.split(";") if p.strip()]
    return partes or None


def _guardar(modelo: type[models.Model], llave: dict[str, Any], valores: dict[str, Any]) -> str:
    objeto, creado = modelo._default_manager.get_or_create(**llave, defaults=valores)
    if creado:
        return "creado"
    if any(getattr(objeto, campo) != valor for campo, valor in valores.items()):
        modelo._default_manager.filter(pk=objeto.pk).update(**valores)
        return "actualizado"
    return "igual"


def cargar_indicadores() -> ResultadoCarga:
    lector = LectorConfigurado()
    resultados: list[str] = []
    with transaction.atomic():
        ambitos: dict[str, int] = {}
        for fila in leer("ambitos"):
            valores = {
                "nombre": fila["nombre"],
                "orden": int(fila["orden"]),
                "es_contexto": _booleano(fila["es_contexto"]),
            }
            resultados.append(_guardar(Ambito, {"clave": fila["clave"]}, valores))
            ambitos[fila["clave"]] = Ambito.objects.get(clave=fila["clave"]).pk

        temas: dict[tuple[str, str], int] = {}
        for fila in leer("temas"):
            llave = {"ambito_id": ambitos[fila["ambito"]], "clave": fila["clave"]}
            resultados.append(_guardar(Tema, llave, {"nombre": fila["nombre"]}))
            temas[(fila["ambito"], fila["clave"])] = Tema.objects.get(**llave).pk

        for fila in leer("indicadores"):
            denominador = fila["denominador"] or None
            validar_indicador(
                clave=fila["clave"],
                clave_catalogo=fila["clave_catalogo"],
                nombre=fila["nombre"],
                definicion=fila["definicion"],
                unidad=fila["unidad"],
                denominador=denominador,
            )
            conjunto_id = lector.id_conjunto(fila["fuente"], fila["conjunto"])
            if conjunto_id is None:
                raise ValueError(f"{fila['clave']}: el conjunto «{fila['conjunto']}» no está sembrado")
            valores = {
                "clave_catalogo": fila["clave_catalogo"],
                "tema_id": temas[(fila["ambito"], fila["tema"])],
                "nombre": fila["nombre"],
                "definicion": fila["definicion"],
                "unidad_id": fila["unidad"],
                "formula": fila["formula"] or None,
                "denominador": denominador,
                "sentido_id": fila["sentido"],
                "nivel_minimo_id": fila["nivel_minimo"],
                "solo_estatal": _booleano(fila["solo_estatal"]),
                "conjunto_id": conjunto_id,
                "variables_origen": _lista(fila["variables_origen"]),
                "frecuencia_id": fila["frecuencia"],
                "es_derivado": _booleano(fila["es_derivado"]),
                "etiquetas": _lista(fila["etiquetas"]),
            }
            resultados.append(_guardar(Indicador, {"clave": fila["clave"]}, valores))

        ids = dict(Indicador.objects.values_list("clave", "pk"))
        for fila in leer("metodologias"):
            llave = {"indicador_id": ids[fila["indicador"]], "version": fila["version"]}
            valores = {
                "vigente_desde": date.fromisoformat(fila["vigente_desde"]),
                "ruptura": _booleano(fila["ruptura"]),
                "nota": fila["nota"] or None,
            }
            resultados.append(_guardar(Metodologia, llave, valores))
    return ResultadoCarga(resultados.count("creado"), resultados.count("actualizado"))
