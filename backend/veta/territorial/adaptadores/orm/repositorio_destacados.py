"""Repositorios de «lo que destaca» y de los datos citables (E5, sesión 2).

Leen `lectura.indicador_territorio` por SQL (el periodo más reciente de cada indicador en cada territorio) y
escriben `lectura.destacado` (en el contexto de seguridad de la campaña) y `oro.dato_citable`.
"""

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from django.db import connection

from veta.territorial.aplicacion.datos_citables import DatoGuardado, ValorCitable
from veta.territorial.dominio.destacados import Destacado as FilaDestacado
from veta.territorial.dominio.destacados import ValorParaDestacar

from .destacados import DatoCitable, Destacado


def _filas(sql: str, parametros: Sequence[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as c:
        c.execute(sql, list(parametros))
        return list(c.fetchall())


def _decimal(valor: Any) -> Decimal | None:
    return None if valor is None else Decimal(valor)


# ------------------------------------------------------------------------------------------- destacados

DESTACAR_SQL = """
WITH ultimo AS (
    SELECT it.indicador_id, max(it.periodo_inicio) AS inicio
    FROM lectura.indicador_territorio it
    WHERE it.nivel = 'municipio' AND left(it.cvegeo, 2) = %s AND it.valor IS NOT NULL
    GROUP BY it.indicador_id
)
SELECT it.valor_id, it.territorio_id, it.indicador_id, i.nombre, i.unidad, i.sentido, it.periodo_etiqueta,
       it.valor, it.valor_estatal, it.lugar_estatal, it.total_lugares, it.cv, coalesce(it.marcas, '{}'),
       it.fuente, it.conjunto, it.valor_anterior, it.periodo_anterior
FROM lectura.indicador_territorio it
JOIN ultimo u ON u.indicador_id = it.indicador_id AND u.inicio = it.periodo_inicio
JOIN oro.indicador i ON i.id = it.indicador_id
WHERE it.nivel = 'municipio' AND left(it.cvegeo, 2) = %s AND it.valor IS NOT NULL
  AND it.lugar_estatal IS NOT NULL
ORDER BY it.indicador_id, it.lugar_estatal, it.cvegeo
"""


class RepositorioDestacadosOrm:
    def valores_para_destacar(self, cve_ent: str) -> list[ValorParaDestacar]:
        return [
            ValorParaDestacar(
                valor_id=f[0],
                territorio_id=f[1],
                indicador_id=f[2],
                indicador=f[3],
                unidad=f[4],
                sentido=f[5],
                periodo=f[6],
                valor=Decimal(f[7]),
                valor_estatal=_decimal(f[8]),
                lugar=f[9],
                total=f[10],
                cv=_decimal(f[11]),
                marcas=tuple(f[12]),
                fuente=f"{f[13]}, {f[14]}",
                valor_anterior=_decimal(f[15]),
                periodo_anterior=f[16],
            )
            for f in _filas(DESTACAR_SQL, [cve_ent, cve_ent])
        ]

    def reemplazar_destacados(self, campana_id: int, filas: Sequence[FilaDestacado]) -> None:
        Destacado.objects.filter(campana_id=campana_id).delete()
        Destacado.objects.bulk_create(
            Destacado(
                campana_id=campana_id,
                territorio_id=f.territorio_id,
                indicador_id=f.indicador_id,
                valor_id=f.valor_id,
                regla=f.regla,
                explicacion=f.explicacion,
                marcas=list(f.marcas) or None,
            )
            for f in filas
        )


# --------------------------------------------------------------------------------------- datos citables

VALOR_RECIENTE_SQL = """
SELECT it.valor_id, it.indicador_id, it.territorio_id, i.tema_id, it.cvegeo, t.nombre, i.nombre, i.unidad,
       it.valor, it.periodo_etiqueta, it.fuente, it.conjunto, it.cv, coalesce(it.marcas, '{}'), ant.id,
       it.valor_anterior, it.periodo_anterior
FROM lectura.indicador_territorio it
JOIN oro.indicador i ON i.id = it.indicador_id
JOIN oro.territorio t ON t.id = it.territorio_id
LEFT JOIN oro.indicador_valor ant
       ON ant.indicador_id = it.indicador_id AND ant.territorio_id = it.territorio_id
      AND ant.metodologia_id = it.metodologia_id AND ant.periodo_etiqueta = it.periodo_anterior
WHERE it.indicador_id = %s AND it.cvegeo = %s AND it.valor IS NOT NULL
ORDER BY it.periodo_inicio DESC, ant.id
LIMIT 1
"""
VALOR_SQL = """
SELECT it.valor_id, it.indicador_id, it.territorio_id, i.tema_id, it.cvegeo, t.nombre, i.nombre, i.unidad,
       it.valor, it.periodo_etiqueta, it.fuente, it.conjunto, it.cv, coalesce(it.marcas, '{}'), ant.id,
       it.valor_anterior, it.periodo_anterior
FROM lectura.indicador_territorio it
JOIN oro.indicador i ON i.id = it.indicador_id
JOIN oro.territorio t ON t.id = it.territorio_id
LEFT JOIN oro.indicador_valor ant
       ON ant.indicador_id = it.indicador_id AND ant.territorio_id = it.territorio_id
      AND ant.metodologia_id = it.metodologia_id AND ant.periodo_etiqueta = it.periodo_anterior
WHERE it.valor_id = %s AND it.valor IS NOT NULL
ORDER BY ant.id
LIMIT 1
"""
DESACTUALIZADOS_SQL = """
SELECT dc.id, ult.valor_id
FROM oro.dato_citable dc
JOIN oro.indicador_valor v ON v.id = dc.indicador_valor_id
JOIN LATERAL (
    SELECT it.valor_id
    FROM lectura.indicador_territorio it
    WHERE it.indicador_id = v.indicador_id AND it.territorio_id = v.territorio_id AND it.valor IS NOT NULL
    ORDER BY it.periodo_inicio DESC
    LIMIT 1
) ult ON true
WHERE dc.vigente AND ult.valor_id <> dc.indicador_valor_id
ORDER BY dc.id
"""


def _valor(f: tuple[Any, ...]) -> ValorCitable:
    return ValorCitable(
        valor_id=f[0],
        indicador_id=f[1],
        territorio_id=f[2],
        tema_id=f[3],
        cvegeo=f[4],
        territorio=f[5],
        indicador=f[6],
        unidad=f[7],
        valor=Decimal(f[8]),
        periodo=f[9],
        fuente=f"{f[10]}, {f[11]}",
        cv=_decimal(f[12]),
        marcas=tuple(f[13]),
        anterior_id=f[14],
        valor_anterior=_decimal(f[15]) if f[14] is not None else None,
        periodo_anterior=f[16] if f[14] is not None else None,
    )


def _guardado(d: DatoCitable) -> DatoGuardado:
    return DatoGuardado(
        id=d.pk,
        valor_id=d.indicador_valor_id,
        tema_id=d.tema_id,
        territorio_id=d.territorio_id,
        frase=d.frase,
        revisado=d.revisado_en is not None,
        vigente=d.vigente,
    )


class RepositorioCitablesOrm:
    def valor_mas_reciente(self, indicador_id: int, cvegeo: str) -> ValorCitable | None:
        filas = _filas(VALOR_RECIENTE_SQL, [indicador_id, cvegeo])
        return _valor(filas[0]) if filas else None

    def valor(self, valor_id: int) -> ValorCitable | None:
        filas = _filas(VALOR_SQL, [valor_id])
        return _valor(filas[0]) if filas else None

    def vigente_de(self, tema_id: int, territorio_id: int) -> DatoGuardado | None:
        d = DatoCitable.objects.filter(tema_id=tema_id, territorio_id=territorio_id, vigente=True).first()
        return None if d is None else _guardado(d)

    def dato(self, dato_id: int) -> DatoGuardado | None:
        d = DatoCitable.objects.filter(pk=dato_id).first()
        return None if d is None else _guardado(d)

    def crear(self, valor: ValorCitable, frase: str, usuario_id: int | None) -> int:
        d = DatoCitable.objects.create(
            tema_id=valor.tema_id,
            territorio_id=valor.territorio_id,
            indicador_valor_id=valor.valor_id,
            indicador_valor_anterior_id=valor.anterior_id,
            frase=frase,
            creado_por=usuario_id,
            actualizado_por=usuario_id,
        )
        # E6: el dato citable es un cálculo; su linaje dice de qué versiones de bronce sale (RT-02, RT-16).
        from ..tareas.linaje_y_retiro import registrar_linaje_citable

        registrar_linaje_citable(d)
        return int(d.pk)

    def retirar(self, dato_id: int, usuario_id: int | None) -> None:
        DatoCitable.objects.filter(pk=dato_id).update(vigente=False, actualizado_por=usuario_id)

    def revisar(self, dato_id: int, frase: str, usuario_id: int | None, ahora: datetime) -> None:
        DatoCitable.objects.filter(pk=dato_id).update(
            frase=frase, revisado_por=usuario_id, revisado_en=ahora, actualizado_por=usuario_id
        )

    def desactualizados(self) -> list[tuple[int, int]]:
        return [(int(a), int(b)) for a, b in _filas(DESACTUALIZADOS_SQL, [])]
