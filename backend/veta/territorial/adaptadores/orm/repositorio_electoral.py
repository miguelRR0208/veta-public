"""Repositorio electoral con el ORM: marcos y secciones (RepositorioMarco) y elecciones, boletas, casillas y
votos (RepositorioElectoral)."""

import csv
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.gis.geos import GEOSGeometry, MultiPolygon

from veta.ingesta.aplicacion.consultas import SeccionLeida
from veta.territorial.aplicacion.actualizar_resultados import EleccionLeida, FilaResultado
from veta.territorial.aplicacion.consolidar_lista_nominal import ListaParaGuardar
from veta.territorial.aplicacion.importar_candidaturas import CandidaturaParaGuardar, ContextoCandidaturas
from veta.territorial.aplicacion.totales_electorales import CasillaConVotos
from veta.territorial.dominio.boleta import Opcion
from veta.territorial.dominio.elecciones import nombre_para_ligar
from veta.territorial.puertos.electoral import (
    CasillaParaGuardar,
    EleccionParaGuardar,
    MarcoParaGuardar,
    SeccionDelMarco,
    SeccionNueva,
)

from .electoral import (
    Candidatura,
    Casilla,
    Eleccion,
    ListaNominalSeccion,
    MarcoElectoral,
    OpcionBoleta,
    OpcionBoletaPartido,
    Partido,
    ResultadoCasilla,
    Seccion,
    SeccionCorrespondencia,
)
from .lectura_electoral import ResultadoTerritorio
from .territorio import EquivalenciaClave, Municipio, Territorio

RUTA_EQUIVALENCIAS_NOMBRE = Path(settings.BASE_DIR) / "catalogos" / "equivalencias_nombre.csv"
SISTEMA_NOMBRE = "nombre"
LOTE = 5_000


def _geometria(wkb: bytes) -> MultiPolygon:
    geometria = GEOSGeometry(memoryview(wkb), srid=6372)
    if not isinstance(geometria, MultiPolygon):
        raise TypeError(f"Se esperaba un MultiPolygon y llegó {geometria.geom_type}")
    return geometria


class RepositorioMarcoOrm:
    def municipios_existentes(self, claves: set[str]) -> set[str]:
        return set(
            Municipio.objects.filter(territorio__cvegeo__in=claves).values_list(
                "territorio__cvegeo", flat=True
            )
        )

    def guardar_marco(self, marco: MarcoParaGuardar) -> int:
        fila, _ = MarcoElectoral.objects.update_or_create(
            entidad_id=marco.cve_ent,
            acuerdo=marco.acuerdo,
            defaults={
                "procesos": marco.procesos,
                "vigente_desde": marco.vigente_desde,
                "distritos_federales": marco.distritos_federales,
                "distritos_locales": marco.distritos_locales,
                "secciones": marco.secciones,
                "version_id": marco.version_id,
            },
        )
        return int(fila.pk)

    def guardar_secciones(self, marco_id: int, secciones: Sequence[SeccionLeida]) -> int:
        municipios = dict(
            Municipio.objects.filter(territorio__cvegeo__in={s.cvegeo_mun for s in secciones}).values_list(
                "territorio__cvegeo", "pk"
            )
        )
        Seccion.objects.bulk_create(
            [
                Seccion(
                    marco_id=marco_id,
                    entidad_id=s.cve_ent,
                    seccion=s.seccion,
                    distrito_federal=s.distrito_federal,
                    distrito_local=s.distrito_local,
                    municipio_id=municipios[s.cvegeo_mun],
                    geom=_geometria(s.geom_wkb),
                )
                for s in secciones
            ],
            update_conflicts=True,
            unique_fields=["marco", "entidad", "seccion"],
            update_fields=["distrito_federal", "distrito_local", "municipio", "geom"],
        )
        return len(secciones)


def _decimal(valor: Fraction | None, decimales: int = 6) -> Decimal | None:
    if valor is None:
        return None
    return (Decimal(valor.numerator) / Decimal(valor.denominator)).quantize(Decimal(1).scaleb(-decimales))


def _resultado_territorio(eleccion_id: int, fila: FilaResultado) -> ResultadoTerritorio:
    r = fila.resultado
    primero, segundo, margen = r.primero_y_segundo()
    votos: dict[str, Fraction] = {
        **r.reparto.por_partido,
        **{k: Fraction(v) for k, v in r.reparto.otros.items()},
    }
    return ResultadoTerritorio(
        eleccion_id=eleccion_id,
        nivel=fila.nivel,
        clave=fila.clave,
        municipio=fila.municipio,
        estimado=fila.estimado,
        total_votos=r.total_votos,
        votacion_total=_decimal(r.reparto.total()) or Decimal(0),
        participacion=_decimal(r.participacion),
        lista_nominal=r.lista_nominal,
        casillas=r.casillas,
        anuladas=r.anuladas,
        actas_rp=r.actas_rp,
        marcadas=r.marcadas,
        votos={k: str(_decimal(v)) for k, v in votos.items()},
        porcentajes={k: str(_decimal(v)) for k, v in r.porcentajes().items()},
        primero=primero,
        segundo=segundo,
        margen=_decimal(margen),
    )


def sembrar_equivalencias_nombre(ruta: Path = RUTA_EQUIVALENCIAS_NOMBRE) -> int:
    """Pasa a `oro.equivalencia_clave` (sistema `nombre`) los nombres de municipio del catálogo que no se
    ligan solos con el del INEGI. Idempotente; los municipios deben existir ya. Devuelve cuántos guardó."""
    with ruta.open(encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    territorios = dict(
        Territorio.objects.filter(cvegeo__in={f["cvegeo"].strip() for f in filas}).values_list("cvegeo", "pk")
    )
    guardadas = 0
    for fila in filas:
        cvegeo = fila["cvegeo"].strip()
        if cvegeo not in territorios:
            continue
        EquivalenciaClave.objects.update_or_create(
            sistema=SISTEMA_NOMBRE,
            clave_externa=nombre_para_ligar(fila["nombre"]),
            vigente_desde=date.fromisoformat(fila["vigente_desde"].strip()),
            defaults={"territorio_id": territorios[cvegeo], "metodo": fila["metodo"].strip()},
        )
        guardadas += 1
    return guardadas


class RepositorioElectoralOrm(RepositorioMarcoOrm):
    def marco_id(self, cve_ent: str, acuerdo: str) -> int | None:
        return (
            MarcoElectoral.objects.filter(entidad__cve_ent=cve_ent, acuerdo=acuerdo)
            .values_list("pk", flat=True)
            .first()
        )

    def secciones_del_marco(self, marco_id: int) -> dict[int, SeccionDelMarco]:
        return {
            numero: SeccionDelMarco(pk, cvegeo, distrito)
            for pk, numero, cvegeo, distrito in Seccion.objects.filter(marco_id=marco_id).values_list(
                "pk", "seccion", "municipio__territorio__cvegeo", "distrito_local"
            )
        }

    def municipios_por_nombre(self, cve_ent: str) -> dict[str, str]:
        sembrar_equivalencias_nombre()
        nombres = {
            nombre_para_ligar(nombre): cvegeo
            for nombre, cvegeo in Territorio.objects.filter(
                nivel_id="municipio", cvegeo__startswith=cve_ent
            ).values_list("nombre", "cvegeo")
        }
        for clave, cvegeo in EquivalenciaClave.objects.filter(
            sistema=SISTEMA_NOMBRE, vigente_hasta__isnull=True, territorio__cvegeo__startswith=cve_ent
        ).values_list("clave_externa", "territorio__cvegeo"):
            nombres.setdefault(clave, cvegeo)
        return nombres

    def guardar_secciones_sin_geometria(
        self, marco_id: int, cve_ent: str, secciones: Sequence[SeccionNueva]
    ) -> dict[int, int]:
        municipios = dict(
            Municipio.objects.filter(territorio__cvegeo__in={s.cvegeo_mun for s in secciones}).values_list(
                "territorio__cvegeo", "pk"
            )
        )
        Seccion.objects.bulk_create(
            [
                Seccion(
                    marco_id=marco_id,
                    entidad_id=cve_ent,
                    seccion=s.seccion,
                    distrito_local=s.distrito_local,
                    municipio_id=municipios[s.cvegeo_mun],
                )
                for s in secciones
            ],
            update_conflicts=True,
            unique_fields=["marco", "entidad", "seccion"],
            update_fields=["distrito_local", "municipio"],
        )
        return dict(
            Seccion.objects.filter(marco_id=marco_id, seccion__in=[s.seccion for s in secciones]).values_list(
                "seccion", "pk"
            )
        )

    def guardar_correspondencias(self, pares: Sequence[tuple[int, int]], base: str, metodo: str) -> int:
        SeccionCorrespondencia.objects.filter(origen_id__in={o for o, _ in pares}).delete()
        SeccionCorrespondencia.objects.bulk_create(
            [
                SeccionCorrespondencia(
                    origen_id=origen, destino_id=destino, proporcion=Decimal(1), base=base, metodo=metodo
                )
                for origen, destino in pares
            ],
            batch_size=LOTE,
        )
        return len(pares)

    def guardar_eleccion(self, eleccion: EleccionParaGuardar) -> int:
        fila, _ = Eleccion.objects.update_or_create(
            entidad_id=eleccion.cve_ent,
            cargo_id=eleccion.cargo,
            anio=eleccion.anio,
            defaults={
                "fecha_jornada": eleccion.fecha_jornada,
                "proceso": eleccion.proceso,
                "marco_id": eleccion.marco_id,
                "tipo_computo": eleccion.tipo_computo,
                "version_id": eleccion.version_id,
            },
        )
        return int(fila.pk)

    def reemplazar_resultados(
        self, eleccion_id: int, opciones: Sequence[Opcion], casillas: Sequence[CasillaParaGuardar]
    ) -> int:
        ResultadoCasilla.objects.filter(casilla__eleccion_id=eleccion_id).delete()
        Casilla.objects.filter(eleccion_id=eleccion_id).delete()
        OpcionBoleta.objects.filter(eleccion_id=eleccion_id).delete()

        partidos = {clave for o in opciones for clave in o.partidos}
        existentes = set(Partido.objects.filter(clave__in=partidos).values_list("clave", flat=True))
        Partido.objects.bulk_create(
            [Partido(clave=c, nombre=c.upper()) for c in sorted(partidos - existentes)]
        )
        id_partido = dict(Partido.objects.filter(clave__in=partidos).values_list("clave", "pk"))

        creadas = OpcionBoleta.objects.bulk_create(
            [
                OpcionBoleta(eleccion_id=eleccion_id, clave_columna=o.clave_columna, tipo_id=o.tipo)
                for o in opciones
            ]
        )
        id_opcion = {o.clave_columna: c.pk for o, c in zip(opciones, creadas, strict=True)}
        OpcionBoletaPartido.objects.bulk_create(
            [
                OpcionBoletaPartido(opcion_boleta_id=id_opcion[o.clave_columna], partido_id=id_partido[p])
                for o in opciones
                for p in o.partidos
            ]
        )

        municipios = dict(
            Municipio.objects.filter(
                territorio__cvegeo__in={c.cvegeo_mun for c in casillas if c.cvegeo_mun}
            ).values_list("territorio__cvegeo", "pk")
        )
        guardadas = Casilla.objects.bulk_create(
            [
                Casilla(
                    eleccion_id=eleccion_id,
                    seccion_id=c.seccion_id,
                    municipio_id=municipios[c.cvegeo_mun] if c.cvegeo_mun else None,
                    distrito_local=c.distrito_local,
                    tipo_id=c.tipo,
                    numero=c.numero,
                    contigua=c.contigua,
                    principio=c.principio,
                    anulada=c.anulada,
                    lista_nominal=c.lista_nominal,
                    total_votos=c.total_votos,
                    instalada=c.instalada,
                    estatus_acta=c.estatus_acta,
                    fila_origen=c.fila_origen,
                    marcas=list(c.marcas) or None,
                )
                for c in casillas
            ],
            batch_size=LOTE,
        )
        ResultadoCasilla.objects.bulk_create(
            [
                ResultadoCasilla(
                    casilla_id=guardada.pk,
                    opcion_boleta_id=id_opcion[v.clave_columna],
                    votos=v.votos,
                    marcas=list(v.marcas) or None,
                )
                for c, guardada in zip(casillas, guardadas, strict=True)
                for v in c.votos
            ],
            batch_size=LOTE,
        )
        return len(guardadas)

    def casillas_con_votos(self, cargo: str, anio: int) -> list[CasillaConVotos]:
        """Las casillas de una elección con sus votos por opción (para los totales y su comprobación)."""
        return self.casillas_de_eleccion(Eleccion.objects.get(cargo_id=cargo, anio=anio).pk)

    def casillas_de_eleccion(self, eleccion_id: int) -> list[CasillaConVotos]:
        opciones = {
            o.pk: Opcion(o.clave_columna, o.tipo_id, tuple(p.clave for p in o.partidos.all()))
            for o in OpcionBoleta.objects.filter(eleccion_id=eleccion_id).prefetch_related("partidos")
        }
        votos: dict[int, list[tuple[Opcion, int]]] = {}
        for casilla_id, opcion_id, cantidad in ResultadoCasilla.objects.filter(
            casilla__eleccion_id=eleccion_id
        ).values_list("casilla_id", "opcion_boleta_id", "votos"):
            votos.setdefault(casilla_id, []).append((opciones[opcion_id], cantidad))
        filas = Casilla.objects.filter(eleccion_id=eleccion_id).values_list(
            "pk",
            "seccion__seccion",
            "municipio__territorio__cvegeo",
            "distrito_local",
            "tipo_id",
            "principio",
            "anulada",
            "lista_nominal",
            "total_votos",
            "marcas",
        )
        return [
            CasillaConVotos(
                seccion=numero,
                cvegeo_mun=cvegeo,
                distrito_local=distrito,
                tipo=tipo,
                principio=principio,
                anulada=anulada,
                lista_nominal=lista,
                total_votos=total,
                votos=votos.get(pk, []),
                marcada=bool(marcas),
            )
            for pk, numero, cvegeo, distrito, tipo, principio, anulada, lista, total, marcas in filas
        ]

    def elecciones(self) -> list[EleccionLeida]:
        return [
            EleccionLeida(pk, str(cve_ent), cargo, anio, proceso)
            for pk, cve_ent, cargo, anio, proceso in Eleccion.objects.order_by("anio", "cargo").values_list(
                "pk", "entidad_id", "cargo_id", "anio", "proceso"
            )
        ]

    def reemplazar_resultados_lectura(self, eleccion_id: int, filas: Sequence[FilaResultado]) -> int:
        ResultadoTerritorio.objects.filter(eleccion_id=eleccion_id).delete()
        ResultadoTerritorio.objects.bulk_create(
            [_resultado_territorio(eleccion_id, f) for f in filas], batch_size=LOTE
        )
        return len(filas)

    def guardar_lista_nominal(
        self, fecha_corte: date, version_id: int, filas: Sequence[ListaParaGuardar]
    ) -> int:
        ListaNominalSeccion.objects.bulk_create(
            [
                ListaNominalSeccion(
                    seccion_id=f.seccion_id,
                    fecha_corte=fecha_corte,
                    total=f.total,
                    hombres=f.hombres,
                    mujeres=f.mujeres,
                    no_binario=f.no_binario,
                    version_id=version_id,
                )
                for f in filas
            ],
            update_conflicts=True,
            unique_fields=["seccion", "fecha_corte"],
            update_fields=["total", "hombres", "mujeres", "no_binario", "version"],
            batch_size=LOTE,
        )
        return len(filas)

    def contexto_candidaturas(self) -> ContextoCandidaturas:
        elecciones = dict(
            ((cargo, anio), pk) for pk, cargo, anio in Eleccion.objects.values_list("pk", "cargo_id", "anio")
        )
        partidos: dict[int, set[str]] = {}
        for eleccion_id, clave in OpcionBoletaPartido.objects.values_list(
            "opcion_boleta__eleccion_id", "partido__clave"
        ):
            partidos.setdefault(eleccion_id, set()).add(clave)
        independientes: dict[int, set[str]] = {}
        for eleccion_id, columna in OpcionBoleta.objects.filter(tipo_id="independiente").values_list(
            "eleccion_id", "clave_columna"
        ):
            independientes.setdefault(eleccion_id, set()).add(columna)
        distritos = (
            Seccion.objects.exclude(distrito_local__isnull=True)
            .values_list("distrito_local", flat=True)
            .order_by("-distrito_local")
            .first()
        )
        actores = set(apps.get_model("plataforma", "Actor").objects.values_list("clave", flat=True))
        return ContextoCandidaturas(
            elecciones=elecciones,
            partidos=partidos,
            independientes=independientes,
            municipios=set(Territorio.objects.filter(nivel_id="municipio").values_list("cvegeo", flat=True)),
            distritos=distritos or 0,
            actores=actores,
        )

    def guardar_candidaturas(self, filas: list[CandidaturaParaGuardar], fuente: str) -> int:
        actores = dict(
            apps.get_model("plataforma", "Actor")
            .objects.filter(clave__in={f.actor_clave for f in filas if f.actor_clave})
            .values_list("clave", "pk")
        )
        for f in filas:
            Candidatura.objects.update_or_create(
                eleccion_id=f.eleccion_id,
                demarcacion_nivel=f.demarcacion_nivel,
                demarcacion_clave=f.demarcacion_clave,
                nombre_candidatura=f.nombre_candidatura,
                defaults={
                    "partidos": list(f.partidos),
                    "opcion_columna": f.opcion_columna,
                    "actor_id": actores.get(f.actor_clave) if f.actor_clave else None,
                    "fuente": fuente,
                },
            )
        return len(filas)
