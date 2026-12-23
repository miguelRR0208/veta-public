"""Integración de punta a punta de los respaldos (E6, ADR-032, criterio de aceptación de E6).

Base real (la de pruebas), `pg_dump` con el rol `veta_respaldo` que crea `asegurar_rol_respaldo`, cifrado
con un par de llaves de age generado en una carpeta temporal, archivo del volumen `bronce` y restauración en
un clúster temporal de PostgreSQL dentro del contenedor. Los conteos esperados se toman de la base misma.
"""

import os
import secrets
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.conf import settings as ajustes
from django.core.management import call_command
from django.db import connection

from veta.plataforma.adaptadores.tareas import respaldos as tareas

Respaldo = apps.get_model("plataforma", "Respaldo")
BitacoraOrm = apps.get_model("plataforma", "BitacoraOrm")
AvisoOrm = apps.get_model("plataforma", "AvisoOrm")

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        shutil.which("age") is None or not (Path(ajustes.VETA_PG_BIN) / "pg_dump").exists(),
        reason="La imagen no trae age ni PostgreSQL 18 (reconstruir veta-dev)",
    ),
]


@pytest.fixture
def llaves(tmp_path: Path) -> tuple[str, Path]:
    clave = tmp_path / "age" / "clave.txt"
    clave.parent.mkdir()
    salida = subprocess.run(["age-keygen", "-o", str(clave)], capture_output=True, check=True, text=True)  # noqa: S603, S607
    publica = next(
        linea.split(": ", 1)[1] for linea in salida.stderr.splitlines() if "public key" in linea.lower()
    )
    return publica.strip(), clave


@pytest.fixture
def entorno(catalogos: None, settings: Any, tmp_path: Path, llaves: tuple[str, Path]) -> Path:
    publica, clave = llaves
    settings.VETA_RESPALDOS_DIR = tmp_path / "respaldos"
    settings.VETA_RESPALDO_AGE_RECIPIENT = publica
    settings.VETA_RESPALDO_CLAVE_PRIVADA = clave
    settings.VETA_RESPALDO_DB_CONTRASENA = secrets.token_urlsafe(24)
    settings.VETA_RESPALDO_DB_USUARIO = "veta_respaldo"
    settings.VETA_RESPALDO_DB_NOMBRE = connection.settings_dict["NAME"]
    bronce = tmp_path / "bronce"
    (bronce / "ab").mkdir(parents=True)
    (bronce / "ab" / "uno.csv").write_bytes(b"Clave,Monto\n10,1\n")
    (bronce / "ab" / "dos.csv").write_bytes(b"Clave,Monto\n20,2\n" * 50)
    settings.VETA_BRONCE_DIR = bronce
    # El rol de solo lectura (lo corre migrar); se crea con el superusuario de la imagen.
    assert os.environ.get("POSTGRES_PASSWORD"), "las pruebas de respaldo necesitan el superusuario"
    call_command("asegurar_rol_respaldo")
    return settings.VETA_RESPALDOS_DIR  # type: ignore[no-any-return]


def test_respaldo_cifrado_se_restaura_con_los_mismos_conteos(entorno: Path) -> None:
    # Vaciar las tablas entre pruebas no vacía las vistas materializadas: otra prueba puede dejarlas con filas
    # de tablas que ya no las tienen, y al restaurar se recalculan vacías. Se ponen al día antes de respaldar.
    with connection.cursor() as cursor:
        cursor.execute("SELECT schemaname, matviewname FROM pg_matviews ORDER BY 1, 2")
        for esquema, vista in cursor.fetchall():
            cursor.execute(f'REFRESH MATERIALIZED VIEW "{esquema}"."{vista}"')
    assert tareas.respaldar_semanal() == 2
    base = Respaldo.objects.get(tipo="base")
    bronce = Respaldo.objects.get(tipo="bronce")
    for r in (base, bronce):
        archivo = entorno / r.ruta
        assert archivo.read_bytes().startswith(b"age-encryption.org/v1")  # nada sin cifrar en el disco
        assert r.bytes == archivo.stat().st_size
    # Los conteos se tomaron de la misma instantánea: los catálogos sembrados están ahí.
    with connection.cursor() as cursor:
        cursor.execute('SELECT count(*) FROM "oro"."dom_tipo_aviso"')
        esperado = cursor.fetchone()[0]
    assert base.conteos["oro.dom_tipo_aviso"] == esperado
    archivos = [p for p in Path(ajustes.VETA_BRONCE_DIR).rglob("*") if p.is_file()]
    assert bronce.conteos == {"archivos": len(archivos), "bytes": sum(p.stat().st_size for p in archivos)}

    resultado = tareas.probar_restauracion_tarea()
    assert resultado is not None and resultado.correcta, resultado
    base.refresh_from_db()
    assert base.restauracion_correcta is True and base.restauracion_probada_en is not None
    assert base.restauracion_detalle["diferencias"] == []
    assert BitacoraOrm.objects.filter(accion_id="restauracion", objeto_id=base.pk).exists()
    assert not AvisoOrm.objects.filter(tipo_id="respaldo_sin_prueba").exists()


def test_sin_clave_publica_no_respalda_y_avisa(entorno: Path, settings: Any) -> None:
    settings.VETA_RESPALDO_AGE_RECIPIENT = ""
    with pytest.raises(RuntimeError, match="clave pública"):
        tareas.respaldar_diario()
    assert not Respaldo.objects.exists()
    assert AvisoOrm.objects.filter(tipo_id="configuracion_incompleta").exists()
    assert not list(entorno.glob("*.age*"))


def test_panel_lista_y_respaldar_ahora(entorno: Path, cliente_verificado: Any) -> None:
    lista = "/admin/plataforma/respaldo/"
    assert cliente_verificado.get(lista).status_code == 200
    assert cliente_verificado.get(lista + "ahora/").status_code == 405  # solo por POST
    respuesta = cliente_verificado.post(lista + "ahora/")
    assert respuesta.status_code == 302
    # En pruebas las tareas corren en el mismo proceso: el respaldo manual ya está.
    assert sorted(Respaldo.objects.filter(clase="manual").values_list("tipo", flat=True)) == [
        "base",
        "bronce",
    ]
    detalle = cliente_verificado.get(f"{lista}{Respaldo.objects.filter(tipo='base').get().pk}/change/")
    assert detalle.status_code == 200 and b"oro:" in detalle.content
