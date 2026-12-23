"""Siembra idempotente de la estructura de «Mi estado» desde backend/catalogos/estado (ADR-043).

Tres archivos: `temas.csv` (temas y subtemas), `tarjetas.csv` y `series.csv`. La semilla dice qué se dibuja;
`visible` es del operador y no se toca aquí. Las series de una tarjeta se reemplazan completas por las del
archivo (son estructura, no datos). Un tema o una tarjeta que sale del CSV no se borra: se oculta en el panel.
Corre después de `cargar_indicadores`: cada serie apunta a una variable de IC-14.
"""

import csv
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction

from veta.territorial.dominio.estado import (
    DefinicionSerie,
    EstructuraInvalida,
    validar_series,
    validar_tarjeta,
)
from veta.territorial.dominio.lecturas_estado import validar_plantilla

from .estado import EstadoSerie, EstadoTarjeta, EstadoTema
from .indicadores import Ambito, Indicador
from .semillas_indicadores import ResultadoCarga, _guardar

DIRECTORIO = Path(settings.BASE_DIR) / "catalogos" / "estado"
COLUMNAS: dict[str, tuple[str, ...]] = {
    "temas": (
        "clave",
        "padre",
        "titulo",
        "descripcion",
        "icono",
        "ambito",
        "orden",
        "titular_indicador",
        "titular_etiqueta",
        "reserva_indicador",
        "reserva_etiqueta",
        "resumen",
    ),
    "tarjetas": (
        "clave",
        "subtema",
        "titulo",
        "subtitulo",
        "tipo",
        "eje",
        "color",
        "unidad",
        "ancho",
        "alto",
        "nivel",
        "centro",
        "maximo",
        "nota",
        "motivo_sin_dato",
        "orden",
        "plantilla",
        "con_lectura",
        "mapa_indicador",
    ),
    "series": ("tarjeta", "orden", "serie", "categoria", "indicador"),
}


def leer(nombre: str, directorio: Path = DIRECTORIO) -> list[dict[str, str]]:
    ruta = directorio / f"{nombre}.csv"
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if tuple(lector.fieldnames or ()) != COLUMNAS[nombre]:
            raise ValueError(f"{ruta.name}: las columnas deben ser exactamente {', '.join(COLUMNAS[nombre])}")
        return [{k: (v or "").strip() for k, v in fila.items()} for fila in lector]


def _obligatorio(clave: str, ids: dict[str, int], donde: str) -> int:
    if clave not in ids:
        raise EstructuraInvalida(f"{donde}: el indicador «{clave}» no está en el catálogo")
    return ids[clave]


def _indicador(clave: str, ids: dict[str, int], donde: str) -> int | None:
    if not clave:
        return None
    if clave not in ids:
        raise EstructuraInvalida(f"{donde}: el indicador «{clave}» no está en el catálogo")
    return ids[clave]


def cargar_estado(directorio: Path = DIRECTORIO) -> ResultadoCarga:
    resultados: list[str] = []
    with transaction.atomic():
        indicadores = dict(Indicador.objects.values_list("clave", "pk"))
        ambitos = dict(Ambito.objects.values_list("clave", "pk"))

        temas: dict[str, int] = {}
        filas_temas = leer("temas", directorio)
        # Primero los temas y luego los subtemas: un subtema apunta a su padre.
        for fila in sorted(filas_temas, key=lambda f: f["padre"] != ""):
            donde = f"tema «{fila['clave']}»"
            if fila["padre"] and fila["padre"] not in temas:
                raise EstructuraInvalida(f"{donde}: su padre «{fila['padre']}» no existe")
            if bool(fila["padre"]) == bool(fila["ambito"]):
                raise EstructuraInvalida(f"{donde}: un tema lleva ámbito y un subtema lleva padre")
            if fila["ambito"] and fila["ambito"] not in ambitos:
                raise EstructuraInvalida(f"{donde}: el ámbito «{fila['ambito']}» no existe")
            valores = {
                "padre_id": temas.get(fila["padre"]),
                "titulo": fila["titulo"],
                "descripcion": fila["descripcion"] or None,
                "icono": fila["icono"],
                "ambito_id": ambitos.get(fila["ambito"]),
                "orden": int(fila["orden"]),
                "titular_indicador_id": _indicador(fila["titular_indicador"], indicadores, donde),
                "titular_etiqueta": fila["titular_etiqueta"] or None,
                "reserva_indicador_id": _indicador(fila["reserva_indicador"], indicadores, donde),
                "reserva_etiqueta": fila["reserva_etiqueta"] or None,
                "resumen": fila["resumen"],
            }
            resultados.append(_guardar(EstadoTema, {"clave": fila["clave"]}, valores))
            temas[fila["clave"]] = EstadoTema.objects.get(clave=fila["clave"]).pk
        subtemas = {f["clave"] for f in filas_temas if f["padre"]}

        tarjetas: dict[str, tuple[int, str]] = {}
        con_plantilla: dict[str, str] = {}  # tarjeta → su tema (para validar los resúmenes)
        padre_de = {f["clave"]: f["padre"] for f in filas_temas}
        for fila in leer("tarjetas", directorio):
            donde = f"tarjeta «{fila['clave']}»"
            if fila["subtema"] not in subtemas:
                raise EstructuraInvalida(f"{donde}: «{fila['subtema']}» no es un subtema")
            try:
                validar_plantilla(fila["clave"], fila["plantilla"], fila["eje"])
            except ValueError as error:
                raise EstructuraInvalida(str(error)) from error
            if fila["con_lectura"] not in ("", "si", "no"):
                raise EstructuraInvalida(f"{donde}: con_lectura es «si», «no» o vacío")
            if fila["con_lectura"] == "si" and not fila["plantilla"]:
                raise EstructuraInvalida(f"{donde}: una lectura en la tarjeta necesita plantilla")
            if fila["mapa_indicador"] and fila["nivel"] != "municipio":
                raise EstructuraInvalida(
                    f"{donde}: «Ver en el mapa» solo en tarjetas que existen por municipio"
                )
            if fila["plantilla"]:
                con_plantilla[fila["clave"]] = padre_de[fila["subtema"]]
            validar_tarjeta(
                clave=fila["clave"],
                tipo=fila["tipo"],
                eje=fila["eje"],
                color=fila["color"],
                alto=fila["alto"],
                ancho=int(fila["ancho"]),
                nivel=fila["nivel"],
                centro=fila["centro"] or None,
            )
            valores_tarjeta: dict[str, Any] = {
                "subtema_id": temas[fila["subtema"]],
                "titulo": fila["titulo"],
                "subtitulo": fila["subtitulo"],
                "tipo": fila["tipo"],
                "eje": fila["eje"],
                "color": fila["color"],
                "unidad": fila["unidad"],
                "ancho": int(fila["ancho"]),
                "alto": fila["alto"],
                "nivel": fila["nivel"],
                "centro": fila["centro"] or None,
                "maximo": Decimal(fila["maximo"]) if fila["maximo"] else None,
                "nota": fila["nota"] or None,
                "motivo_sin_dato": fila["motivo_sin_dato"] or None,
                "orden": int(fila["orden"]),
                "plantilla": fila["plantilla"],
                "con_lectura": fila["con_lectura"] == "si",
                "mapa_indicador_id": _indicador(fila["mapa_indicador"], indicadores, donde),
            }
            resultados.append(_guardar(EstadoTarjeta, {"clave": fila["clave"]}, valores_tarjeta))
            tarjetas[fila["clave"]] = (EstadoTarjeta.objects.get(clave=fila["clave"]).pk, fila["eje"])

        for fila in filas_temas:
            for clave in (c.strip() for c in fila["resumen"].split(";") if c.strip()):
                if con_plantilla.get(clave) != fila["clave"]:
                    raise EstructuraInvalida(
                        f"tema «{fila['clave']}»: su resumen pide «{clave}», "
                        "que no es una tarjeta suya con plantilla"
                    )

        por_tarjeta: dict[str, list[dict[str, str]]] = {clave: [] for clave in tarjetas}
        for fila in leer("series", directorio):
            if fila["tarjeta"] not in tarjetas:
                raise EstructuraInvalida(f"series.csv: la tarjeta «{fila['tarjeta']}» no existe")
            por_tarjeta[fila["tarjeta"]].append(fila)
        for clave, filas in por_tarjeta.items():
            tarjeta_id, eje = tarjetas[clave]
            validar_series(
                clave, eje, [DefinicionSerie(f["serie"], f["categoria"], f["indicador"]) for f in filas]
            )
            nuevas = [
                (
                    int(f["orden"]),
                    f["serie"],
                    f["categoria"],
                    _obligatorio(f["indicador"], indicadores, clave),
                )
                for f in filas
            ]
            actuales = list(
                EstadoSerie.objects.filter(tarjeta_id=tarjeta_id)
                .order_by("orden")
                .values_list("orden", "serie", "categoria", "indicador_id")
            )
            if sorted(nuevas) == actuales:
                continue
            EstadoSerie.objects.filter(tarjeta_id=tarjeta_id).delete()
            EstadoSerie.objects.bulk_create(
                EstadoSerie(tarjeta_id=tarjeta_id, orden=o, serie=s, categoria=c, indicador_id=i)
                for o, s, c, i in nuevas
            )
            resultados.append("actualizado" if actuales else "creado")
    return ResultadoCarga(resultados.count("creado"), resultados.count("actualizado"))
