"""Unidad: reglas y casos de uso de los respaldos (E6, ADR-032), con falsos (sin base, sin age)."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from veta.plataforma.aplicacion import respaldos
from veta.plataforma.dominio import respaldos as d
from veta.plataforma.dominio.respaldos import RespaldoGuardado
from veta.plataforma.puertos.respaldos import ArchivoCifrado, ErrorRespaldo, RespaldoNuevo

AHORA = datetime(2026, 11, 8, 2, 0, tzinfo=UTC)


def _r(i: int, horas: float, tipo: str = "base", clase: str = "diario", **extra: Any) -> RespaldoGuardado:
    return RespaldoGuardado(i, AHORA - timedelta(hours=horas), tipo, clase, f"r{i}", "a" * 64, 10, **extra)


# ---------------------------------------------------------------------------------------- dominio
def test_por_eliminar_conserva_los_mas_recientes_por_clase_y_tipo() -> None:
    diarios = [_r(i, i * 24) for i in range(1, 10)]  # 9 diarios: sobran los 2 más viejos
    semanales = [_r(20 + i, i * 168, clase="semanal") for i in range(6)]
    bronce = [_r(40 + i, i * 168, tipo="bronce", clase="semanal") for i in range(5)]
    ya_borrado = _r(99, 1000, eliminado_en=AHORA)
    sobran = d.por_eliminar([*diarios, *semanales, *bronce, ya_borrado])
    esperados = (
        [r.id for r in sorted(diarios, key=lambda r: r.momento, reverse=True)][
            d.CONSERVAR[("diario", "base")] :
        ]
        + [r.id for r in sorted(semanales, key=lambda r: r.momento, reverse=True)][4:]
        + [r.id for r in sorted(bronce, key=lambda r: r.momento, reverse=True)][4:]
    )
    assert sobran == sorted(esperados)


def test_atraso_y_prueba_vencida() -> None:
    assert d.atrasado(None, AHORA)
    assert not d.atrasado(AHORA - timedelta(hours=d.HORAS_ATRASO), AHORA)
    assert d.atrasado(AHORA - timedelta(hours=d.HORAS_ATRASO, seconds=1), AHORA)
    assert not d.prueba_vencida(None, None, AHORA)  # sin respaldos ya avisa el atraso
    recien = AHORA - timedelta(days=2)
    assert not d.prueba_vencida(None, recien, AHORA)  # el primer respaldo aún no cumple el plazo
    viejo = AHORA - timedelta(days=d.DIAS_PRUEBA, seconds=1)
    assert d.prueba_vencida(None, viejo, AHORA)
    assert not d.prueba_vencida(AHORA - timedelta(days=1), viejo, AHORA)


def test_diferencias_y_por_esquema() -> None:
    antes = {"oro.a": 3, "oro.b": 2, "bronce.c": 1}
    assert d.diferencias(antes, dict(antes)) == []
    faltas = d.diferencias(antes, {"oro.a": 3, "oro.b": 1, "plata.x": 4})
    assert faltas == [
        "bronce.c: falta al restaurar (tenía 1)",
        "oro.b: 2 al respaldar, 1 al restaurar",
        "plata.x: aparece al restaurar (4)",
    ]
    assert d.por_esquema(antes) == {"bronce": 1, "oro": 5}


def test_nombre_y_ventana() -> None:
    assert d.nombre_archivo("base", "diario", AHORA) == "veta-base-diario-20261108T020000Z.dump.age"
    assert d.nombre_archivo("bronce", "semanal", AHORA).endswith(".tar.age")
    with pytest.raises(ValueError, match="desconocido"):
        d.nombre_archivo("otro", "diario", AHORA)
    assert d.dentro_de_ventana("diario", AHORA - timedelta(hours=1), AHORA)
    assert not d.dentro_de_ventana("diario", AHORA - timedelta(hours=13), AHORA)
    assert not d.dentro_de_ventana("manual", AHORA, AHORA)


# ------------------------------------------------------------------------------------------ falsos
class RepoFalso:
    def __init__(self) -> None:
        self.filas: dict[int, RespaldoGuardado] = {}
        self.avisos_abiertos: set[str] = set()

    def guardar(self, nuevo: RespaldoNuevo) -> int:
        i = len(self.filas) + 1
        self.filas[i] = RespaldoGuardado(
            i,
            nuevo.momento,
            nuevo.tipo,
            nuevo.clase,
            nuevo.ruta,
            nuevo.sha256,
            nuevo.bytes,
            dict(nuevo.conteos),
        )
        return i

    def todos(self) -> list[RespaldoGuardado]:
        return list(self.filas.values())

    def marcar_eliminado(self, respaldo_id: int, momento: datetime) -> None:
        self.filas[respaldo_id] = replace(self.filas[respaldo_id], eliminado_en=momento)

    def registrar_prueba(
        self, respaldo_id: int, momento: datetime, correcta: bool, detalle: Mapping[str, Any]
    ) -> None:
        self.filas[respaldo_id] = replace(
            self.filas[respaldo_id], restauracion_probada_en=momento, restauracion_correcta=correcta
        )

    def ultima_prueba_correcta(self) -> datetime | None:
        return max(
            (
                r.restauracion_probada_en
                for r in self.filas.values()
                if r.restauracion_correcta and r.tipo == "base" and r.restauracion_probada_en
            ),
            default=None,
        )

    def hay_aviso_abierto(self, tipo: str) -> bool:
        return tipo in self.avisos_abiertos


class RespaldadorFalso:
    def __init__(self, conteos: Mapping[str, int], restaurados: Mapping[str, int] | None = None) -> None:
        self.conteos = dict(conteos)
        self.restaurados = dict(restaurados if restaurados is not None else conteos)
        self.eliminados: list[str] = []
        self.falla: ErrorRespaldo | None = None
        self.privado_leido: Mapping[str, int] = {"archivos": 9, "bytes": 7}

    def _archivo(self, destino: Path, conteos: Mapping[str, int]) -> ArchivoCifrado:
        if self.falla:
            raise self.falla
        return ArchivoCifrado(destino, "b" * 64, 100, conteos)

    def respaldar_base(self, destino: Path) -> ArchivoCifrado:
        return self._archivo(destino, self.conteos)

    def respaldar_bronce(self, destino: Path) -> ArchivoCifrado:
        return self._archivo(destino, {"archivos": 2, "bytes": 30})

    def restaurar_base(self, origen: Path) -> Mapping[str, int]:
        return self.restaurados

    def leer_bronce(self, origen: Path) -> Mapping[str, int]:
        return {"archivos": 2, "bytes": 30}

    def respaldar_privado(self, destino: Path) -> ArchivoCifrado:
        return self._archivo(destino, {"archivos": 9, "bytes": 7})

    def leer_privado(self, origen: Path) -> Mapping[str, int]:
        return self.privado_leido

    def eliminar(self, ruta: Path) -> None:
        self.eliminados.append(ruta.name)


class OperacionFalsa(respaldos.Operacion):
    def __init__(self) -> None:
        self.avisos: list[tuple[str, str]] = []
        self.bitacora: list[tuple[str, dict[str, Any]]] = []

    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        self.bitacora.append((accion, datos))

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        self.avisos.append((tipo, mensaje))


CONTEOS = {"oro.municipio": 58, "bronce.version": 4}


# --------------------------------------------------------------------------------------- respaldar
def test_respaldar_registra_rota_y_no_repite_en_su_ventana(tmp_path: Path) -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    for i in range(d.CONSERVAR[("diario", "base")]):  # una semana de diarios ya hecha
        repo.guardar(RespaldoNuevo(AHORA - timedelta(days=i + 1), "base", "diario", f"v{i}", "c" * 64, 5, {}))
    falso = RespaldadorFalso(CONTEOS)
    creados = respaldos.respaldar(
        "diario", ahora=AHORA, carpeta=tmp_path, respaldador=falso, repo=repo, operacion=op
    )
    assert len(creados) == 1 and repo.filas[creados[0]].conteos == CONTEOS
    assert [a for a, _ in op.bitacora] == ["respaldo"]
    assert falso.eliminados == ["v6"]  # el más viejo sobra
    # Recuperar tareas vencidas al encender no repite el diario dentro de su ventana.
    assert respaldos.respaldar("diario", ahora=AHORA, carpeta=tmp_path, respaldador=falso, repo=repo) == []


def test_respaldo_semanal_incluye_bronce_y_una_falla_avisa(tmp_path: Path) -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    falso = RespaldadorFalso(CONTEOS)
    creados = respaldos.respaldar(
        "semanal",
        ahora=AHORA,
        carpeta=tmp_path,
        respaldador=falso,
        repo=repo,
        incluir_bronce=True,
        operacion=op,
    )
    assert sorted(repo.filas[i].tipo for i in creados) == ["base", "bronce"]

    falso.falla = ErrorRespaldo("Falta la clave pública", "configuracion_incompleta")
    with pytest.raises(ErrorRespaldo):
        respaldos.respaldar(
            "manual", ahora=AHORA, carpeta=tmp_path, respaldador=falso, repo=repo, operacion=op
        )
    assert op.avisos[-1][0] == "configuracion_incompleta"


def test_la_carpeta_privada_va_con_la_base_y_su_prueba_cuenta(tmp_path: Path) -> None:
    """Cierre de E8: los datos reales de actores (carpeta privada) se respaldan cifrados con cada respaldo
    de la base, se rotan igual y la prueba de restauración los recorre."""
    repo, op = RepoFalso(), OperacionFalsa()
    falso = RespaldadorFalso(CONTEOS)
    creados = respaldos.respaldar(
        "diario",
        ahora=AHORA,
        carpeta=tmp_path,
        respaldador=falso,
        repo=repo,
        incluir_privado=True,
        operacion=op,
    )
    assert sorted(repo.filas[i].tipo for i in creados) == ["base", "privado"]
    assert d.nombre_archivo("privado", "diario", AHORA).endswith(".tar.age")
    bien = respaldos.probar_restauracion(
        ahora=AHORA, carpeta=tmp_path, respaldador=falso, repo=repo, operacion=op
    )
    assert bien is not None and bien.correcta

    falso.privado_leido = {"archivos": 8, "bytes": 7}  # falta un archivo al restaurar
    mal = respaldos.probar_restauracion(
        ahora=AHORA, carpeta=tmp_path, respaldador=falso, repo=repo, operacion=op, forzar=True
    )
    assert mal is not None and not mal.correcta and op.avisos[-1][0] == "respaldo_sin_prueba"


# ------------------------------------------------------------------------------------------ prueba
def test_prueba_correcta_y_prueba_que_no_cuadra(tmp_path: Path) -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    respaldos.respaldar(
        "semanal",
        ahora=AHORA,
        carpeta=tmp_path,
        respaldador=RespaldadorFalso(CONTEOS),
        repo=repo,
        incluir_bronce=True,
        operacion=OperacionFalsa(),
    )
    bien = respaldos.probar_restauracion(
        ahora=AHORA, carpeta=tmp_path, respaldador=RespaldadorFalso(CONTEOS), repo=repo, operacion=op
    )
    assert bien is not None and bien.correcta and op.avisos == []
    assert repo.ultima_prueba_correcta() == AHORA
    # Dentro de su ventana no se repite, salvo que se fuerce.
    assert (
        respaldos.probar_restauracion(
            ahora=AHORA, carpeta=tmp_path, respaldador=RespaldadorFalso(CONTEOS), repo=repo
        )
        is None
    )

    mal = respaldos.probar_restauracion(
        ahora=AHORA,
        carpeta=tmp_path,
        respaldador=RespaldadorFalso(CONTEOS, {**CONTEOS, "oro.municipio": 57}),
        repo=repo,
        operacion=op,
        forzar=True,
    )
    assert mal is not None and not mal.correcta
    assert mal.diferencias == d.diferencias(CONTEOS, {**CONTEOS, "oro.municipio": 57})
    assert op.avisos[-1][0] == "respaldo_sin_prueba"


def test_vigilar_avisa_una_sola_vez() -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    repo.guardar(RespaldoNuevo(AHORA - timedelta(days=10), "base", "diario", "v", "c" * 64, 5, {}))
    assert respaldos.vigilar(ahora=AHORA, repo=repo, operacion=op) == [
        "respaldo_atrasado",
        "respaldo_sin_prueba",
    ]
    repo.avisos_abiertos |= {"respaldo_atrasado", "respaldo_sin_prueba"}
    assert respaldos.vigilar(ahora=AHORA, repo=repo, operacion=op) == []
