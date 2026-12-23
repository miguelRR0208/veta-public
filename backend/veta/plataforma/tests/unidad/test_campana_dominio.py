"""Unidad: entidad Campaña (RF-G-01) y su regla de exclusividad por elección.

Regla del 2 nov 2026: una persona puede tener precampaña y campaña de la misma elección, pero no activas a
la vez. La exclusividad es por elección (cargo, entidad, demarcación y año), sin importar el candidato.
"""

from datetime import date

import pytest

from veta.plataforma.dominio.campana import (
    Campana,
    CampanaInvalida,
    Eleccion,
    Membresia,
    puede_activar,
)

GUBER_2027 = Eleccion(cargo="gubernatura", cve_ent="32", anio=2027)


def _campana(**cambios: object) -> Campana:
    datos: dict[str, object] = {"id": 1, "nombre": "Campaña A", "eleccion": GUBER_2027, "etapa": "campana"}
    datos.update(cambios)
    return Campana(**datos)  # type: ignore[arg-type]


class TestEleccion:
    def test_estatal_sin_demarcacion(self) -> None:
        assert GUBER_2027.demarcacion is None

    @pytest.mark.parametrize("cargo", ["ayuntamiento", "diputacion_local", "diputacion_federal"])
    def test_cargo_no_estatal_exige_demarcacion(self, cargo: str) -> None:
        with pytest.raises(CampanaInvalida, match="demarcación"):
            Eleccion(cargo=cargo, cve_ent="32", anio=2027)
        assert Eleccion(cargo=cargo, cve_ent="32", anio=2027, demarcacion="32010").demarcacion == "32010"

    @pytest.mark.parametrize("cargo", ["gubernatura", "senaduria"])
    def test_cargo_estatal_no_admite_demarcacion(self, cargo: str) -> None:
        with pytest.raises(CampanaInvalida, match="demarcación"):
            Eleccion(cargo=cargo, cve_ent="32", anio=2027, demarcacion="32010")

    @pytest.mark.parametrize("cve_ent", ["3", "320", "00", "33", "ab", ""])
    def test_entidad_es_clave_de_dos_digitos_entre_01_y_32(self, cve_ent: str) -> None:
        with pytest.raises(CampanaInvalida, match="entidad"):
            Eleccion(cargo="gubernatura", cve_ent=cve_ent, anio=2027)

    @pytest.mark.parametrize("anio", [0, 999, 10000, -2027])
    def test_anio_de_cuatro_cifras(self, anio: int) -> None:
        with pytest.raises(CampanaInvalida, match="año"):
            Eleccion(cargo="gubernatura", cve_ent="32", anio=anio)

    def test_cargo_desconocido(self) -> None:
        with pytest.raises(CampanaInvalida, match="cargo"):
            Eleccion(cargo="regiduria", cve_ent="32", anio=2027)


class TestCampana:
    def test_valores_por_defecto(self) -> None:
        c = _campana()
        assert (c.estado, c.candidato_actor_id, c.plazo_retencion_dias) == ("activa", None, None)

    @pytest.mark.parametrize("nombre", ["", "   "])
    def test_nombre_obligatorio(self, nombre: str) -> None:
        with pytest.raises(CampanaInvalida, match="nombre"):
            _campana(nombre=nombre)

    def test_nombre_se_guarda_sin_espacios_sobrantes(self) -> None:
        assert _campana(nombre="  Campaña A  ").nombre == "Campaña A"

    def test_etapa_y_estado_validos(self) -> None:
        with pytest.raises(CampanaInvalida, match="etapa"):
            _campana(etapa="intercampana")
        with pytest.raises(CampanaInvalida, match="estado"):
            _campana(estado="pausada")

    def test_fin_de_contrato_no_antes_del_inicio(self) -> None:
        with pytest.raises(CampanaInvalida, match="contrato"):
            _campana(inicio_contrato=date(2027, 1, 2), fin_contrato=date(2027, 1, 1))
        assert _campana(inicio_contrato=date(2027, 1, 1), fin_contrato=date(2027, 1, 1)).fin_contrato

    def test_plazo_de_retencion_no_negativo(self) -> None:
        with pytest.raises(CampanaInvalida, match="retención"):
            _campana(plazo_retencion_dias=-1)
        assert _campana(plazo_retencion_dias=0).plazo_retencion_dias == 0


class TestExclusividad:
    def test_dos_activas_de_la_misma_eleccion_chocan(self) -> None:
        assert _campana(id=1).choca_con(_campana(id=2, nombre="Otra"))

    def test_precampana_y_campana_de_la_misma_eleccion_chocan_si_ambas_estan_activas(self) -> None:
        assert _campana(id=1, etapa="precampana").choca_con(_campana(id=2, etapa="campana"))

    def test_precampana_cerrada_no_choca_con_la_campana(self) -> None:
        assert not _campana(id=1, etapa="precampana", estado="cerrada").choca_con(_campana(id=2))

    def test_elecciones_distintas_no_chocan(self) -> None:
        otra = Eleccion(cargo="gubernatura", cve_ent="32", anio=2033)
        assert not _campana(id=1).choca_con(_campana(id=2, eleccion=otra))

    def test_demarcaciones_distintas_no_chocan(self) -> None:
        fresnillo = Eleccion(cargo="ayuntamiento", cve_ent="32", anio=2027, demarcacion="32010")
        zacatecas = Eleccion(cargo="ayuntamiento", cve_ent="32", anio=2027, demarcacion="32056")
        assert not _campana(id=1, eleccion=fresnillo).choca_con(_campana(id=2, eleccion=zacatecas))

    def test_una_campana_no_choca_consigo_misma(self) -> None:
        c = _campana(id=1)
        assert not c.choca_con(c)


class TestPuedeActivar:
    def test_miembro_activo_de_campana_activa_o_cerrada(self) -> None:
        assert puede_activar(
            Membresia(campana_id=1, usuario_id=2, rol="operador", activo=True, estado="activa")
        )
        assert puede_activar(
            Membresia(campana_id=1, usuario_id=2, rol="operador", activo=True, estado="cerrada")
        )

    def test_sin_membresia_o_inactivo_o_borrada_no(self) -> None:
        assert not puede_activar(None)
        assert not puede_activar(Membresia(1, 2, "operador", activo=False, estado="activa"))
        assert not puede_activar(Membresia(1, 2, "operador", activo=True, estado="borrada"))
