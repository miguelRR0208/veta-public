"""Implementación con el ORM de las consultas de plata que ingesta ofrece a otros módulos."""

from datetime import date
from typing import Any

from django.db.models import QuerySet

from veta.ingesta.aplicacion.consultas import (
    ActaLeida,
    EntidadLeida,
    FilaTabularLeida,
    LinajeVersion,
    ListaNominalLeida,
    LocalidadLeida,
    MunicipioLeido,
    SeccionLeida,
    TerritorioEicLeido,
)
from veta.ingesta.dominio.estatales import ESTIMADORES

from ..conjuntos.derfe import CONJUNTO_LISTA_NOMINAL
from ..conjuntos.eic2025 import CONJUNTO_EIC2025
from ..conjuntos.eic2025 import TABLA as TABLA_EIC
from ..conjuntos.estatales import TABLA as TABLA_TABULAR  # «plata.dato_tabular», la de todos los tabulares
from ..conjuntos.ieez import CONJUNTO_IEEZ_2021, CONJUNTO_IEEZ_2024
from ..conjuntos.ieez import TABLA as TABLA_IEEZ
from ..conjuntos.iter2020 import CONJUNTO_ITER2020
from ..conjuntos.mg2025 import CONJUNTO_MG2025
from ..conjuntos.mgs_ine import CONJUNTO_MGS_SECCION
from .bronce import Conjunto, Version
from .plata import MarcaCalidad
from .plata_derfe import ListaNominalSeccionIne
from .plata_eic2025 import TerritorioEic2025
from .plata_ieez import ComputoCasillaIeez
from .plata_ine import SeccionIne
from .plata_iter2020 import LocalidadIter2020
from .plata_mg2025 import EntidadMg2025, MunicipioMg2025
from .plata_tabular import DatoTabular


def _es_del_conjunto(version_id: int, conjunto: tuple[str, str]) -> bool:
    fuente, nombre = conjunto
    return Version.objects.filter(
        pk=version_id, conjunto__fuente__clave=fuente, conjunto__nombre=nombre
    ).exists()


def _marcas_tabulares(datos: QuerySet[DatoTabular]) -> dict[tuple[int, str], tuple[str, ...]]:
    """Marcas de calidad por (fila de origen, variable). En `plata.dato_tabular` la marca apunta a una fila de
    su fila de origen y lleva la variable en `columna`; como en la EIC, solo viajan las de una variable (las
    de toda la fila, sin columna, se quedan en plata)."""
    marcadas = list(
        MarcaCalidad.objects.filter(
            tabla=TABLA_TABULAR, fila_id__in=datos.values("pk"), columna__isnull=False
        ).values_list("fila_id", "columna", "tipo_id")
    )
    if not marcadas:
        return {}
    origen_de = dict(
        DatoTabular.objects.filter(pk__in={f for f, _, _ in marcadas}).values_list("pk", "fila_origen")
    )
    salida: dict[tuple[int, str], list[str]] = {}
    for fila_id, columna, tipo in marcadas:
        if columna is None:  # no ocurre por el filtro; lo pide el tipo
            continue
        propias = salida.setdefault((origen_de[fila_id], columna), [])
        if tipo not in propias:
            propias.append(tipo)
    return {llave: tuple(tipos) for llave, tipos in salida.items()}


class LectorTerritorioPlataOrm:
    def es_secciones_ine(self, version_id: int) -> bool:
        return _es_del_conjunto(version_id, CONJUNTO_MGS_SECCION)

    def secciones_ine(self, version_id: int) -> list[SeccionLeida]:
        return [
            SeccionLeida(
                s.cve_ent,
                s.seccion,
                s.cvegeo,
                s.distrito_federal,
                s.distrito_local,
                s.tipo_ine,
                bytes(s.geom.wkb),
            )
            for s in SeccionIne.objects.filter(version_id=version_id, carga__vigente=True).order_by(
                "cve_ent", "seccion"
            )
        ]

    def es_lista_nominal(self, version_id: int) -> bool:
        return _es_del_conjunto(version_id, CONJUNTO_LISTA_NOMINAL)

    def lista_nominal(self, version_id: int) -> list[ListaNominalLeida]:
        return [
            ListaNominalLeida(f.cve_ent, f.seccion, f.total, f.hombres, f.mujeres, f.no_binario)
            for f in ListaNominalSeccionIne.objects.filter(
                version_id=version_id, carga__vigente=True
            ).order_by("fila_origen")
        ]

    def es_computos_ieez(self, version_id: int) -> bool:
        return any(_es_del_conjunto(version_id, c) for c in (CONJUNTO_IEEZ_2021, CONJUNTO_IEEZ_2024))

    def actas_ieez(self, version_id: int) -> list[ActaLeida]:
        filas = ComputoCasillaIeez.objects.filter(version_id=version_id, carga__vigente=True)
        marcas: dict[int, dict[str, list[str]]] = {}
        for fila_id, columna, tipo in MarcaCalidad.objects.filter(
            tabla=TABLA_IEEZ, fila_id__in=filas.values("pk")
        ).values_list("fila_id", "columna", "tipo_id"):
            marcas.setdefault(fila_id, {}).setdefault(columna or "", []).append(tipo)
        return [
            ActaLeida(
                fila_origen=c.fila_origen,
                proceso=c.proceso,
                cargo=c.cargo,
                hoja=c.hoja,
                fila_hoja=c.fila_hoja,
                distrito_local=c.distrito_local,
                municipio_ieez=c.municipio_ieez,
                seccion=c.seccion,
                tipo_casilla=c.tipo_casilla,
                id_casilla=c.id_casilla,
                ext_contigua=c.ext_contigua,
                principio=c.principio,
                anulada=c.anulada,
                lista_nominal=c.lista_nominal,
                total_votos=c.total_votos,
                estatus_acta=c.estatus_acta,
                instalada=c.instalada,
                votos=dict(c.votos),
                marcas=marcas.get(c.pk, {}),
            )
            for c in filas.order_by("fila_origen")
        ]

    def es_eic2025(self, version_id: int) -> bool:
        return _es_del_conjunto(version_id, CONJUNTO_EIC2025)

    def fecha_corte(self, version_id: int) -> date | None:
        return Version.objects.values_list("fecha_corte", flat=True).get(pk=version_id)

    def conjunto_de_version(self, version_id: int) -> int:
        return int(Version.objects.values_list("conjunto_id", flat=True).get(pk=version_id))

    def territorios_eic(self, version_id: int) -> list[TerritorioEicLeido]:
        territorios = list(
            TerritorioEic2025.objects.filter(version_id=version_id, carga__vigente=True).order_by("cvegeo")
        )
        marcas: dict[int, dict[str, list[str]]] = {}
        for fila_id, columna, tipo in MarcaCalidad.objects.filter(
            tabla=TABLA_EIC, fila_id__in=[t.pk for t in territorios]
        ).values_list("fila_id", "columna", "tipo_id"):
            marcas.setdefault(fila_id, {}).setdefault(columna or "", []).append(tipo)
        return [
            TerritorioEicLeido(
                cvegeo=t.cvegeo,
                nivel=t.nivel,
                censo_completo=t.censo_completo,
                muestra_insuficiente=t.muestra_insuficiente,
                valores=t.valores,
                marcas=marcas.get(t.pk, {}),
            )
            for t in territorios
        ]

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        version = Version.objects.select_related("conjunto__fuente").filter(pk=version_id).first()
        if version is None:
            return None
        fuente = version.conjunto.fuente
        return LinajeVersion(
            fuente_clave=fuente.clave,
            institucion=fuente.institucion,
            siglas=fuente.siglas,
            licencia=fuente.licencia,
            atribucion=fuente.atribucion,
            conjunto=version.conjunto.nombre,
            nombre_original=version.nombre_original,
            sha256=version.sha256,
            bytes=version.bytes,
            mecanismo=version.mecanismo_usado_id,
            fecha_publicacion=version.fecha_publicacion,
            fecha_corte=version.fecha_corte,
            fecha_obtencion=version.fecha_obtencion,
        )

    def id_conjunto(self, fuente: str, nombre: str) -> int | None:
        return (
            Conjunto.objects.filter(fuente__clave=fuente, nombre=nombre).values_list("pk", flat=True).first()
        )

    # ---------------------------------------------------------------------------------- tabular (E7)
    def filas_tabulares(self, version_id: int) -> list[FilaTabularLeida]:
        datos = DatoTabular.objects.filter(version_id=version_id, carga__vigente=True)
        marcas = _marcas_tabulares(datos)
        return [
            FilaTabularLeida(
                d.fila_origen,
                d.cvegeo,
                d.variable,
                d.valor,
                d.texto,
                dict(d.dimensiones or {}),
                marcas.get((d.fila_origen, d.variable), ()),
                {e: getattr(d, e) for e in ESTIMADORES if getattr(d, e) is not None},
            )
            for d in datos.order_by("fila_origen", "variable")
        ]

    def ambitos_00l(self, version_id: int) -> list[tuple[str, str]]:
        return [
            (d.cvegeo, d.texto or "")
            for d in DatoTabular.objects.filter(
                version_id=version_id, variable="ambito", carga__vigente=True
            ).order_by("cvegeo")
        ]

    def es_denue(self, version_id: int) -> bool:
        config = (
            Version.objects.filter(pk=version_id).values_list("conjunto__configuracion", flat=True).first()
        )
        return isinstance(config, dict) and config.get("api") == "denue"

    def configuracion_de_version(self, version_id: int) -> dict[str, Any]:
        config = (
            Version.objects.filter(pk=version_id).values_list("conjunto__configuracion", flat=True).first()
        )
        return dict(config) if isinstance(config, dict) else {}

    def es_iter2020(self, version_id: int) -> bool:
        return _es_del_conjunto(version_id, CONJUNTO_ITER2020)

    def localidades_del_iter(self, version_id: int) -> list[LocalidadLeida]:
        return [
            LocalidadLeida(
                loc.cvegeo,
                loc.cve_ent + loc.cve_mun,
                loc.nom_loc,
                bytes(loc.punto.wkb) if loc.punto else None,
                loc.pobtot,
            )
            for loc in LocalidadIter2020.objects.filter(version_id=version_id, carga__vigente=True).order_by(
                "cvegeo"
            )
        ]

    def es_marco_geoestadistico(self, version_id: int) -> bool:
        fuente, nombre = CONJUNTO_MG2025
        return Version.objects.filter(
            pk=version_id, conjunto__fuente__clave=fuente, conjunto__nombre=nombre
        ).exists()

    def territorio_del_marco(self, version_id: int) -> tuple[list[EntidadLeida], list[MunicipioLeido]]:
        entidades = [
            EntidadLeida(e.cvegeo, e.nomgeo, bytes(e.geom.wkb))
            for e in EntidadMg2025.objects.filter(version_id=version_id, carga__vigente=True).order_by(
                "cvegeo"
            )
        ]
        municipios = [
            MunicipioLeido(m.cvegeo, m.cve_ent, m.cve_mun, m.nomgeo, bytes(m.geom.wkb))
            for m in MunicipioMg2025.objects.filter(version_id=version_id, carga__vigente=True).order_by(
                "cvegeo"
            )
        ]
        return entidades, municipios
