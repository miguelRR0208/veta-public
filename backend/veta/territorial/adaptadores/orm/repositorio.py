"""Repositorio del catálogo territorial con el ORM (implementa RepositorioTerritorio)."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.contrib.gis.geos import GEOSGeometry

from veta.ingesta.aplicacion.consultas import LocalidadLeida
from veta.territorial.dominio.claves import nivel_de_clave, normalizar_nombre

from .territorio import Entidad, Localidad, Municipio, Territorio

_KM2 = Decimal("0.0001")


def _geometria(wkb: bytes) -> GEOSGeometry:
    geometria = GEOSGeometry(memoryview(wkb))
    geometria.srid = 6372
    return geometria


class RepositorioTerritorioOrm:
    def guardar_entidad(self, cve_ent: str, nombre: str, geom_wkb: bytes, version_id: int) -> None:
        nivel_de_clave(cve_ent)
        territorio, _ = Territorio.objects.update_or_create(
            cvegeo=cve_ent,
            defaults={
                "nivel_id": "entidad",
                "nombre": nombre,
                "nombre_normalizado": normalizar_nombre(nombre),
            },
        )
        Entidad.objects.update_or_create(
            territorio=territorio,
            defaults={"cve_ent": cve_ent, "geom": _geometria(geom_wkb), "version_id": version_id},
        )

    def guardar_municipio(
        self, cvegeo: str, cve_ent: str, cve_mun: str, nombre: str, geom_wkb: bytes, version_id: int
    ) -> None:
        if nivel_de_clave(cvegeo) != "municipio" or cvegeo != cve_ent + cve_mun:
            raise ValueError(f"«{cvegeo}» no es la clave del municipio {cve_mun} de la entidad {cve_ent}")
        padre = Territorio.objects.get(cvegeo=cve_ent)
        territorio, _ = Territorio.objects.update_or_create(
            cvegeo=cvegeo,
            defaults={
                "nivel_id": "municipio",
                "nombre": nombre,
                "nombre_normalizado": normalizar_nombre(nombre),
                "padre": padre,
            },
        )
        geometria = _geometria(geom_wkb)
        Municipio.objects.update_or_create(
            territorio=territorio,
            defaults={
                "entidad_id": cve_ent,
                "cve_mun": cve_mun,
                # Área desde la geometría en EPSG:6372 (metros cuadrados a km²).
                "area_km2": (Decimal(str(geometria.area)) / Decimal(1_000_000)).quantize(_KM2),
                "geom": geometria,
                "version_id": version_id,
            },
        )

    # --- Localidades (por lotes: el ITER de una entidad trae miles)

    def municipios_existentes(self, claves: set[str]) -> set[str]:
        return set(
            Municipio.objects.filter(territorio__cvegeo__in=claves).values_list(
                "territorio__cvegeo", flat=True
            )
        )

    def guardar_localidades(self, localidades: Sequence[LocalidadLeida], version_id: int) -> int:
        for localidad in localidades:
            if nivel_de_clave(localidad.cvegeo) != "localidad" or not localidad.cvegeo.startswith(
                localidad.cvegeo_mun
            ):
                raise ValueError(
                    f"«{localidad.cvegeo}» no es una localidad del municipio {localidad.cvegeo_mun}"
                )
        municipios = dict(
            Municipio.objects.filter(
                territorio__cvegeo__in={loc.cvegeo_mun for loc in localidades}
            ).values_list("territorio__cvegeo", "territorio_id")
        )
        territorios = Territorio.objects.bulk_create(
            [
                Territorio(
                    nivel_id="localidad",
                    cvegeo=loc.cvegeo,
                    nombre=loc.nombre,
                    nombre_normalizado=normalizar_nombre(loc.nombre),
                    padre_id=municipios[loc.cvegeo_mun],
                )
                for loc in localidades
            ],
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["cvegeo"],
            update_fields=["nombre", "nombre_normalizado", "padre", "actualizado_en"],
        )
        Localidad.objects.bulk_create(
            [
                Localidad(
                    territorio_id=territorio.pk,
                    municipio_id=municipios[loc.cvegeo_mun],
                    punto=_punto(loc.punto_wkb),
                    poblacion_2020=loc.poblacion,
                    version_id=version_id,
                )
                for loc, territorio in zip(localidades, territorios, strict=True)
            ],
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["territorio"],
            update_fields=["municipio", "punto", "poblacion_2020", "version", "actualizado_en"],
        )
        return len(localidades)

    def guardar_ambitos(self, ambitos: Sequence[tuple[str, str]]) -> tuple[int, list[str]]:
        """El ámbito de cada localidad de la capa `00l` (E7, Sesión 2).

        Actualiza solo las localidades que ya están en el catálogo; devuelve las claves que no
        están para que el caso de uso se detenga en vez de inventarlas.
        """
        existentes = set(
            Localidad.objects.filter(territorio__cvegeo__in={c for c, _ in ambitos}).values_list(
                "territorio__cvegeo", flat=True
            )
        )
        no_encontradas = sorted({c for c, _ in ambitos} - existentes)
        for ambito in ("urbana", "rural"):
            claves = [c for c, a in ambitos if a == ambito and c in existentes]
            if claves:
                Localidad.objects.filter(territorio__cvegeo__in=claves).update(ambito_id=ambito)
        return len(ambitos) - len(no_encontradas), no_encontradas


def _punto(wkb: bytes | None) -> Any:
    """Punto de la localidad (EPSG:6372) o vacío si el ITER no trae coordenadas."""
    return _geometria(wkb) if wkb else None
