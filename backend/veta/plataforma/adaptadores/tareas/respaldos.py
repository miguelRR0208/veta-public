"""Tareas de Django-Q2 de los respaldos (ADR-032). Las programa `programar_tareas`:

- `respaldar_diario` (02:00): la base.
- `respaldar_semanal` (domingo, 02:30): la base y el volumen `bronce`.
- `probar_restauracion_tarea` (lunes, 05:00): restaura el último respaldo en un clúster temporal.
- `vigilar_respaldos` (cada hora): avisos de respaldo atrasado o sin prueba.
- `respaldar_ahora`: la encola el botón «Respaldar ahora» del panel (base y `bronce`, clase manual).

Si el equipo estuvo apagado, el planificador corre las vencidas al encender; los casos de uso no repiten un
respaldo dentro de su ventana. Cada respaldo lleva también la carpeta privada (`VETA_PRIVADO_DIR`) si está
montada y trae archivos.
"""

from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from veta.plataforma.aplicacion import respaldos
from veta.plataforma.aplicacion.respaldos import ResultadoPrueba

from ..orm.respaldos_repo import RepositorioRespaldosOrm
from ..respaldos.local import ConexionBase, RespaldadorLocal


def respaldador() -> RespaldadorLocal:
    base = settings.DATABASES["default"]
    return RespaldadorLocal(
        base=ConexionBase(
            host=str(base["HOST"]),
            puerto=str(base["PORT"]),
            nombre=str(settings.VETA_RESPALDO_DB_NOMBRE or base["NAME"]),
            usuario=str(settings.VETA_RESPALDO_DB_USUARIO),
            contrasena=str(settings.VETA_RESPALDO_DB_CONTRASENA),
        ),
        destinatario=str(settings.VETA_RESPALDO_AGE_RECIPIENT),
        clave_privada=Path(settings.VETA_RESPALDO_CLAVE_PRIVADA),
        bronce=Path(settings.VETA_BRONCE_DIR),
        pg_bin=Path(settings.VETA_PG_BIN),
        privado=_privado(),
    )


def _privado() -> Path | None:
    """La carpeta privada si está configurada y trae al menos un archivo."""
    carpeta = getattr(settings, "VETA_PRIVADO_DIR", None)
    if carpeta is None or not Path(carpeta).is_dir():
        return None
    return Path(carpeta) if any(p.is_file() for p in Path(carpeta).rglob("*")) else None


def _respaldar(clase: str, incluir_bronce: bool, usuario_id: int | None = None) -> int:
    # Sin una transacción que lo envuelva todo: si un respaldo falla, su aviso y lo ya registrado quedan.
    creados = respaldos.respaldar(
        clase,
        ahora=timezone.now(),
        carpeta=Path(settings.VETA_RESPALDOS_DIR),
        respaldador=respaldador(),
        repo=RepositorioRespaldosOrm(),
        incluir_bronce=incluir_bronce,
        incluir_privado=_privado() is not None,
        usuario_id=usuario_id,
    )
    return len(creados)


def respaldar_diario() -> int:
    return _respaldar("diario", incluir_bronce=False)


def respaldar_semanal() -> int:
    return _respaldar("semanal", incluir_bronce=True)


def respaldar_ahora(usuario_id: int | None = None) -> int:
    return _respaldar("manual", incluir_bronce=True, usuario_id=usuario_id)


def probar_restauracion_tarea() -> ResultadoPrueba | None:
    return respaldos.probar_restauracion(
        ahora=timezone.now(),
        carpeta=Path(settings.VETA_RESPALDOS_DIR),
        respaldador=respaldador(),
        repo=RepositorioRespaldosOrm(),
    )


def vigilar_respaldos() -> list[str]:
    with transaction.atomic():
        return respaldos.vigilar(ahora=timezone.now(), repo=RepositorioRespaldosOrm())
