"""Respaldos en el equipo (ADR-032): `pg_dump` y archivo del volumen `bronce`, cifrados con `age`.

- La base se vuelca con el rol `veta_respaldo` (solo lectura y sin seguridad por fila, para que nada quede
  fuera) en formato personalizado. Los conteos por tabla salen de la **misma instantánea** que el volcado
  (`pg_export_snapshot` + `pg_dump --snapshot`), así la prueba compara exactamente lo respaldado.
- El volumen `bronce` se empaqueta con `tarfile` directo hacia `age`: nada sin cifrar toca el disco.
- La prueba de restauración levanta un clúster temporal de PostgreSQL dentro del contenedor (sin socket de
  Docker ni red: solo un socket de Unix en una carpeta temporal), restaura, cuenta y lo borra todo. La clave
  privada se monta en solo lectura y nunca se copia.
- Ningún secreto va en la línea de comandos: la contraseña viaja en `PGPASSWORD`. Los errores se recortan
  y no llevan la ruta de la clave.
"""

import fcntl
import hashlib
import os
import subprocess  # programas fijos del sistema, sin shell
import tarfile
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

import psycopg
from psycopg import sql

from veta.plataforma.puertos.respaldos import ArchivoCifrado, ErrorRespaldo

AGE = "age"
MAX_ERROR = 600
# Tablas propias de la base: todo esquema menos los del sistema y lo que crea una extensión (PostGIS).
_TABLAS = """
SELECT n.nspname, c.relname, c.relkind
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p', 'm')
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%%'
  AND n.nspname NOT LIKE 'pg_temp%%'
  AND (c.relkind <> 'm' OR c.relispopulated)
  AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype = 'e')
ORDER BY 1, 2
"""


@dataclass(frozen=True)
class ConexionBase:
    host: str
    puerto: str
    nombre: str
    usuario: str
    contrasena: str


def _recortar(texto: bytes | str) -> str:
    if isinstance(texto, bytes):
        texto = texto.decode("utf-8", errors="replace")
    return " ".join(texto.split())[:MAX_ERROR]


def contar_tablas(conexion: psycopg.Connection) -> dict[str, int]:
    """Filas por tabla (`esquema.tabla`) con la conexión y la transacción que se le den."""
    conteos: dict[str, int] = {}
    for esquema, tabla, _ in conexion.execute(_TABLAS).fetchall():
        consulta = sql.SQL("SELECT count(*) FROM {}.{}").format(
            sql.Identifier(esquema), sql.Identifier(tabla)
        )
        fila = conexion.execute(consulta).fetchone()
        conteos[f"{esquema}.{tabla}"] = int(fila[0]) if fila else 0
    return conteos


def _sha256(ruta: Path) -> str:
    huella = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for trozo in iter(lambda: archivo.read(1 << 20), b""):
            huella.update(trozo)
    return huella.hexdigest()


@contextmanager
def _candado(carpeta: Path) -> Iterator[None]:
    """Un solo respaldo o prueba a la vez (el planificador podría encolar dos al recuperar vencidas)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    with (carpeta / ".candado").open("w") as archivo:
        try:
            fcntl.flock(archivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ErrorRespaldo("Ya hay un respaldo o una prueba en curso") from error
        try:
            yield
        finally:
            fcntl.flock(archivo, fcntl.LOCK_UN)


class RespaldadorLocal:
    def __init__(
        self,
        *,
        base: ConexionBase,
        destinatario: str,
        clave_privada: Path,
        bronce: Path,
        pg_bin: Path,
        temporal: Path | None = None,
        privado: Path | None = None,
    ) -> None:
        self.base = base
        self.destinatario = destinatario.strip()
        self.clave_privada = clave_privada
        self.bronce = bronce
        self.pg_bin = pg_bin
        self.temporal = temporal
        self.privado = privado

    # ------------------------------------------------------------------------------------- auxiliares
    def _programa(self, nombre: str) -> str:
        return str(self.pg_bin / nombre)

    def _cifrador(self, destino: Path) -> subprocess.Popen[bytes]:
        if not self.destinatario.startswith("age1"):
            raise ErrorRespaldo(
                "Falta la clave pública de cifrado (VETA_RESPALDO_AGE_RECIPIENT) o no es de age",
                "configuracion_incompleta",
            )
        return subprocess.Popen(  # noqa: S603
            [AGE, "--encrypt", "--recipient", self.destinatario, "--output", str(destino)],
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def _descifrador(self, origen: Path) -> subprocess.Popen[bytes]:
        if not self.clave_privada.is_file():
            raise ErrorRespaldo(
                "Falta la clave privada de age montada en el trabajador (solo lectura)",
                "configuracion_incompleta",
            )
        if not origen.is_file():
            raise ErrorRespaldo(f"No está el archivo del respaldo «{origen.name}»")
        return subprocess.Popen(  # noqa: S603
            [AGE, "--decrypt", "--identity", str(self.clave_privada), str(origen)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def _entorno(self, contrasena: str | None = None) -> dict[str, str]:
        entorno = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "VETA_", "POSTGRES_"))}
        if contrasena is not None:
            entorno["PGPASSWORD"] = contrasena
        return entorno

    @staticmethod
    def _cerrar(destino: Path, parcial: Path) -> ArchivoCifrado:
        parcial.replace(destino)
        return ArchivoCifrado(destino, _sha256(destino), destino.stat().st_size, {})

    # ---------------------------------------------------------------------------------------- base
    def respaldar_base(self, destino: Path) -> ArchivoCifrado:
        parcial = destino.with_name(destino.name + ".parcial")
        b = self.base
        with _candado(destino.parent):
            try:
                conexion = psycopg.connect(
                    host=b.host,
                    port=b.puerto,
                    dbname=b.nombre,
                    user=b.usuario,
                    password=b.contrasena,
                    autocommit=True,
                    connect_timeout=15,
                )
            except psycopg.Error as error:
                raise ErrorRespaldo(
                    f"No se pudo conectar a la base para respaldar: {_recortar(str(error))}"
                ) from error
            try:
                conexion.execute("BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                fila = conexion.execute("SELECT pg_export_snapshot()").fetchone()
                instantanea = str(fila[0]) if fila else ""
                conteos = contar_tablas(conexion)
                cifrador = self._cifrador(parcial)
                with tempfile.TemporaryFile() as errores_dump:
                    volcado = subprocess.Popen(  # noqa: S603
                        [
                            self._programa("pg_dump"),
                            "--format=custom",
                            f"--snapshot={instantanea}",
                            "--host",
                            b.host,
                            "--port",
                            b.puerto,
                            "--username",
                            b.usuario,
                            "--no-password",
                            "--dbname",
                            b.nombre,
                        ],
                        stdout=cifrador.stdin,
                        stderr=errores_dump,
                        env=self._entorno(b.contrasena),
                    )
                    if cifrador.stdin is not None:
                        cifrador.stdin.close()
                    codigo_volcado = volcado.wait()
                    _, errores_age = cifrador.communicate()
                    errores_dump.seek(0)
                    texto_dump = errores_dump.read()
                conexion.execute("COMMIT")
            finally:
                conexion.close()
            if codigo_volcado != 0 or cifrador.returncode != 0:
                parcial.unlink(missing_ok=True)
                raise ErrorRespaldo(
                    f"pg_dump terminó con {codigo_volcado} y age con {cifrador.returncode}: "
                    f"{_recortar(texto_dump or errores_age)}"
                )
            archivo = self._cerrar(destino, parcial)
        return ArchivoCifrado(archivo.ruta, archivo.sha256, archivo.bytes, conteos)

    # -------------------------------------------------------------------------------------- bronce
    def respaldar_bronce(self, destino: Path) -> ArchivoCifrado:
        return self._empaquetar(self.bronce, destino, "el volumen bronce")

    def leer_bronce(self, origen: Path) -> Mapping[str, int]:
        return self._recorrer(origen, "de bronce")

    # ------------------------------------------------------------------------------------- privado
    def respaldar_privado(self, destino: Path) -> ArchivoCifrado:
        if self.privado is None:
            raise ErrorRespaldo("No hay carpeta privada configurada (VETA_PRIVADO_DIR)")
        return self._empaquetar(self.privado, destino, "la carpeta privada")

    def leer_privado(self, origen: Path) -> Mapping[str, int]:
        return self._recorrer(origen, "de la carpeta privada")

    # ------------------------------------------------------------------------------- tar cifrado
    def _empaquetar(self, carpeta: Path, destino: Path, que: str) -> ArchivoCifrado:
        parcial = destino.with_name(destino.name + ".parcial")
        archivos = total = 0
        with _candado(destino.parent):
            cifrador = self._cifrador(parcial)
            entrada: IO[bytes] | None = cifrador.stdin
            try:
                with tarfile.open(fileobj=entrada, mode="w|") as tar:
                    for ruta in sorted(carpeta.rglob("*")) if carpeta.is_dir() else []:
                        if ruta.is_file() and not ruta.is_symlink():
                            tar.add(ruta, arcname=str(ruta.relative_to(carpeta)), recursive=False)
                            archivos += 1
                            total += ruta.stat().st_size
            except (OSError, tarfile.TarError) as error:
                cifrador.kill()
                parcial.unlink(missing_ok=True)
                raise ErrorRespaldo(f"No se pudo empaquetar {que}: {_recortar(str(error))}") from error
            finally:
                if entrada is not None and not entrada.closed:
                    entrada.close()
            _, errores_age = cifrador.communicate()
            if cifrador.returncode != 0:
                parcial.unlink(missing_ok=True)
                raise ErrorRespaldo(f"age terminó con {cifrador.returncode}: {_recortar(errores_age)}")
            archivo = self._cerrar(destino, parcial)
        return ArchivoCifrado(
            archivo.ruta, archivo.sha256, archivo.bytes, {"archivos": archivos, "bytes": total}
        )

    def _recorrer(self, origen: Path, que: str) -> Mapping[str, int]:
        archivos = total = 0
        with _candado(origen.parent):
            descifrador = self._descifrador(origen)
            try:
                with tarfile.open(fileobj=descifrador.stdout, mode="r|") as tar:
                    for miembro in tar:
                        if miembro.isfile():
                            archivos += 1
                            total += miembro.size
            except tarfile.TarError as error:
                descifrador.kill()
                raise ErrorRespaldo(f"El archivo {que} no se pudo leer: {_recortar(str(error))}") from error
            _, errores = descifrador.communicate()
            if descifrador.returncode != 0:
                raise ErrorRespaldo(f"age no pudo descifrar: {_recortar(errores)}")
        return {"archivos": archivos, "bytes": total}

    # ----------------------------------------------------------------------------- restauración
    def _correr(self, argumentos: list[str]) -> None:
        resultado = subprocess.run(argumentos, capture_output=True, check=False, env=self._entorno())  # noqa: S603
        if resultado.returncode != 0:
            programa = Path(argumentos[0]).name
            raise ErrorRespaldo(
                f"{programa} terminó con {resultado.returncode}: {_recortar(resultado.stderr)}"
            )

    def restaurar_base(self, origen: Path) -> Mapping[str, int]:
        with (
            _candado(origen.parent),
            tempfile.TemporaryDirectory(prefix="veta-prueba-", dir=self.temporal) as d,
        ):
            carpeta = Path(d)
            datos = carpeta / "datos"
            usuario = "veta_prueba"
            self._correr(
                [
                    self._programa("initdb"),
                    "--pgdata",
                    str(datos),
                    "--username",
                    usuario,
                    "--auth",
                    "trust",
                    "--encoding",
                    "UTF8",
                    "--locale",
                    "C.UTF-8",
                    "--no-sync",
                ]
            )
            opciones = (
                f"-c listen_addresses='' -k {carpeta} -c fsync=off -c full_page_writes=off "
                "-c dynamic_shared_memory_type=mmap -c max_parallel_workers_per_gather=0"
            )
            self._correr(
                [
                    self._programa("pg_ctl"),
                    "--pgdata",
                    str(datos),
                    "--options",
                    opciones,
                    "--wait",
                    "--log",
                    str(carpeta / "registro.txt"),
                    "start",
                ]
            )
            try:
                return self._restaurar_en(carpeta, usuario, origen)
            finally:
                subprocess.run(  # noqa: S603
                    [self._programa("pg_ctl"), "--pgdata", str(datos), "--mode", "fast", "--wait", "stop"],
                    capture_output=True,
                    check=False,
                    env=self._entorno(),
                )

    def _restaurar_en(self, carpeta: Path, usuario: str, origen: Path) -> Mapping[str, int]:
        nombre = "veta_prueba"
        conexion_admin = psycopg.connect(host=str(carpeta), dbname="postgres", user=usuario, autocommit=True)
        with conexion_admin:
            # Los roles que nombran los permisos y las políticas del volcado (sin contraseña ni acceso).
            for rol in ("veta_owner", "veta_app", "veta_respaldo"):
                conexion_admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(rol)))
            conexion_admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
        descifrador = self._descifrador(origen)
        restauracion = subprocess.run(  # noqa: S603
            [
                self._programa("pg_restore"),
                "--host",
                str(carpeta),
                "--username",
                usuario,
                "--dbname",
                nombre,
                "--no-owner",
            ],
            stdin=descifrador.stdout,
            capture_output=True,
            check=False,
            env=self._entorno(),
        )
        _, errores_age = descifrador.communicate()
        if descifrador.returncode != 0:
            raise ErrorRespaldo(f"age no pudo descifrar: {_recortar(errores_age)}")
        if restauracion.returncode != 0:
            # pg_restore sigue ante errores sueltos; el veredicto lo dan los conteos, pero se deja dicho.
            errores = _recortar(restauracion.stderr)
            if "errors ignored on restore" not in errores:
                raise ErrorRespaldo(f"pg_restore terminó con {restauracion.returncode}: {errores}")
        with psycopg.connect(host=str(carpeta), dbname=nombre, user=usuario, autocommit=True) as conexion:
            return contar_tablas(conexion)

    def eliminar(self, ruta: Path) -> None:
        ruta.unlink(missing_ok=True)
