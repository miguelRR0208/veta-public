"""Implementación del puerto de «Mi estado»: la estructura por el ORM y las cifras con SQL sobre
`lectura.indicador_territorio` (ADR-014, ADR-043). La entidad sale de la campaña activa (la seguridad por
fila decide si la sesión la ve) y, sin campaña, de `VETA_ENTIDADES`."""

from collections.abc import Sequence
from decimal import Decimal

from django.apps import apps
from django.conf import settings
from django.db import connection

from veta.territorial.dominio.estado import DefinicionSerie, Punto
from veta.territorial.puertos.estado import EntidadLeida, LecturaVisible, TarjetaLeida, TemaLeido

from .estado import EstadoLectura, EstadoSerie, EstadoTarjeta, EstadoTema
from .indicadores import Indicador
from .territorio import Municipio, Territorio
from .valores import IndicadorReferencia


class LectorEstadoOrm:
    def entidad(self, campana_id: int | None) -> EntidadLeida | None:
        cve_ent: str | None = None
        if campana_id is not None:
            cve_ent = (
                apps.get_model("plataforma", "Campana")
                .objects.filter(pk=campana_id)
                .values_list("cve_ent", flat=True)
                .first()
            )
        if cve_ent is None:
            entidades = [str(e) for e in settings.VETA_ENTIDADES]
            cve_ent = entidades[0] if entidades else None
        if cve_ent is None:
            return None
        nombre = Territorio.objects.filter(cvegeo=cve_ent, nivel_id="entidad").values_list(
            "nombre", flat=True
        )
        if not nombre:
            return None
        return EntidadLeida(
            cvegeo=cve_ent,
            nombre=nombre[0],
            municipios=Municipio.objects.filter(entidad__cve_ent=cve_ent).count(),
        )

    def temas(self) -> list[TemaLeido]:
        filas = (
            EstadoTema.objects.filter(visible=True)
            .exclude(padre__visible=False)
            .select_related("padre", "ambito", "titular_indicador", "reserva_indicador")
            .order_by("orden", "clave")
        )
        return [
            TemaLeido(
                clave=t.clave,
                padre=t.padre.clave if t.padre is not None else None,
                titulo=t.titulo,
                descripcion=t.descripcion,
                icono=t.icono,
                ambito=t.ambito.nombre if t.ambito is not None else None,
                titular_indicador=t.titular_indicador.clave if t.titular_indicador is not None else None,
                titular_etiqueta=t.titular_etiqueta,
                reserva_indicador=t.reserva_indicador.clave if t.reserva_indicador is not None else None,
                reserva_etiqueta=t.reserva_etiqueta,
                resumen=tuple(c.strip() for c in t.resumen.split(";") if c.strip()),
            )
            for t in filas
        ]

    def tarjetas(self, tema: str | None = None) -> list[TarjetaLeida]:
        consulta = EstadoTarjeta.objects.filter(
            visible=True, subtema__visible=True, subtema__padre__visible=True
        )
        if tema is not None:
            consulta = consulta.filter(subtema__padre__clave=tema)
        filas = consulta.select_related("subtema", "mapa_indicador").order_by(
            "subtema__padre__orden", "subtema__orden", "orden", "clave"
        )
        return [
            TarjetaLeida(
                clave=t.clave,
                subtema=t.subtema.clave,
                titulo=t.titulo,
                subtitulo=t.subtitulo,
                tipo=t.tipo,
                eje=t.eje,
                color=t.color,
                unidad=t.unidad,
                ancho=t.ancho,
                alto=t.alto,
                nivel=t.nivel,
                centro=t.centro,
                maximo=t.maximo,
                nota=t.nota,
                motivo_sin_dato=t.motivo_sin_dato,
                plantilla=t.plantilla,
                con_lectura=t.con_lectura,
                mapa_indicador=t.mapa_indicador.clave if t.mapa_indicador is not None else None,
            )
            for t in filas
        ]

    def series(self, tarjetas: Sequence[str]) -> dict[str, list[DefinicionSerie]]:
        salida: dict[str, list[DefinicionSerie]] = {clave: [] for clave in tarjetas}
        filas = (
            EstadoSerie.objects.filter(tarjeta__clave__in=list(tarjetas))
            .order_by("tarjeta_id", "orden")
            .values_list("tarjeta__clave", "serie", "categoria", "indicador__clave")
        )
        for tarjeta, serie, categoria, indicador in filas:
            salida[tarjeta].append(DefinicionSerie(serie, categoria, indicador))
        return salida

    def puntos(self, cvegeo: str, indicadores: Sequence[str]) -> dict[str, list[Punto]]:
        salida: dict[str, list[Punto]] = {}
        if not indicadores:
            return salida
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT i.clave, it.periodo_etiqueta, it.periodo_inicio, it.periodo_fin, it.valor,
                       it.valor_id, it.marcas, it.metodologia_id, m.ruptura, it.fuente, it.version_id,
                       it.fecha_corte
                FROM lectura.indicador_territorio it
                JOIN oro.indicador i ON i.id = it.indicador_id
                JOIN oro.metodologia m ON m.id = it.metodologia_id
                WHERE it.cvegeo = %s AND i.clave = ANY(%s)
                ORDER BY i.clave, it.periodo_inicio, it.metodologia_id
                """,
                [cvegeo, list(indicadores)],
            )
            for f in cursor.fetchall():
                salida.setdefault(f[0], []).append(
                    Punto(
                        indicador=f[0],
                        periodo=f[1],
                        inicio=f[2],
                        fin=f[3],
                        valor=f[4],
                        dato_id=int(f[5]),
                        marcas=tuple(f[6] or ()),
                        metodologia_id=int(f[7]),
                        ruptura=bool(f[8]),
                        fuente=f[9],
                        version_id=int(f[10]),
                        fecha_corte=f[11],
                    )
                )
        return salida

    def referencias(self, indicadores: Sequence[str]) -> dict[str, dict[str, Decimal | None]]:
        salida: dict[str, dict[str, Decimal | None]] = {}
        if not indicadores:
            return salida
        # Si un periodo tuviera dos metodologías, manda la más nueva (como en las series del estado).
        filas = (
            IndicadorReferencia.objects.filter(indicador__clave__in=list(indicadores))
            .order_by("indicador__clave", "periodo_inicio", "metodologia__vigente_desde")
            .values_list("indicador__clave", "periodo_etiqueta", "valor")
        )
        for clave, periodo, valor in filas:
            salida.setdefault(clave, {})[periodo] = valor
        return salida

    def lecturas(self, cvegeo: str) -> dict[tuple[str, str], LecturaVisible]:
        filas = EstadoLectura.objects.filter(
            cvegeo=cvegeo, vigente=True, revisada_en__isnull=False
        ).select_related("tema", "tarjeta")
        salida: dict[tuple[str, str], LecturaVisible] = {}
        for f in filas:
            if f.tema is not None:
                duenio = ("tema", f.tema.clave)
            elif f.tarjeta is not None:
                duenio = ("tarjeta", f.tarjeta.clave)
            else:  # la base no lo permite (estado_lectura_de_tema_o_tarjeta)
                continue
            salida[duenio] = LecturaVisible(
                periodo=f.periodo,
                texto=f.texto,
                cifra=f.cifra,
                cifra_texto=f.cifra_texto,
                etiqueta=f.etiqueta,
            )
        return salida

    def con_datos(self, cvegeo: str, indicadores: Sequence[str]) -> set[str]:
        if not indicadores:
            return set()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT DISTINCT i.clave
                FROM lectura.indicador_territorio it
                JOIN oro.indicador i ON i.id = it.indicador_id
                WHERE it.cvegeo = %s AND i.clave = ANY(%s) AND it.valor IS NOT NULL
                """,
                [cvegeo, list(indicadores)],
            )
            return {f[0] for f in cursor.fetchall()}

    def unidades(self, indicadores: Sequence[str]) -> dict[str, str]:
        return dict(Indicador.objects.filter(clave__in=list(indicadores)).values_list("clave", "unidad_id"))
