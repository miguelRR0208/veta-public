"""Fixtures comunes de pytest (ADR-023): base PostGIS real, catálogos sembrados y campañas de prueba.

Las campañas y usuarios de prueba son sintéticos («Campaña A», «operador-a»): ningún dato de
personas (R9).
"""

import os
from collections.abc import Callable, Iterator
from typing import Any

import psycopg
import pytest
from django.contrib.auth import get_user_model
from django.db import connection

from veta.plataforma.adaptadores.orm.actor import Actor
from veta.plataforma.adaptadores.orm.campana import Campana, Miembro, reservar_id_campana
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.orm.semillas import cargar_dominios
from veta.territorial.adaptadores.orm.semillas import sembrar_entidades


@pytest.fixture
def catalogos(transactional_db: None) -> None:
    """Catálogos cerrados y las 32 entidades (la campaña apunta a su entidad, ADR-035)."""
    cargar_dominios()
    sembrar_entidades()


@pytest.fixture
def actores_base(catalogos: None) -> dict[str, int]:
    """Actores sintéticos (nada de personas reales): un candidato, un rival, un referente, un partido y una
    coalición. Los reales se dan de alta desde la aplicación o llegan con el paquete del discurso."""
    ejemplos = [
        ("candidato_a", "Candidato A", "contendiente"),
        ("rival_a", "Rival A", "contendiente"),
        ("referente_a", "Referente A", "referente"),
        ("partido_a", "Partido A", "partido_coalicion"),
        ("coalicion_x", "Coalición X", "partido_coalicion"),
    ]
    return {c: Actor.objects.create(clave=c, nombre=n, tipo_id=t).pk for c, n, t in ejemplos}


@pytest.fixture
def crear_usuario(transactional_db: None) -> Callable[[str], Any]:
    def _crear(nombre: str) -> Any:
        return get_user_model().objects.create_user(username=nombre, password=None)

    return _crear


@pytest.fixture
def crear_campana(catalogos: None) -> Callable[..., Campana]:
    """Crea una campaña activa y, si se pasan, sus miembros con rol operador."""

    def _crear(nombre: str, *, anio: int = 2027, miembros: tuple[Any, ...] = (), **campos: Any) -> Campana:
        nuevo_id = reservar_id_campana()
        valores: dict[str, Any] = {
            "cargo_id": "gubernatura",
            "cve_ent": "32",
            "anio_eleccion": anio,
            "etapa_id": "campana",
            "estado_id": "activa",
            **campos,
        }
        with contexto_seguridad(None, [nuevo_id]):
            campana = Campana.objects.create(id=nuevo_id, nombre=nombre, **valores)
            for usuario in miembros:
                Miembro.objects.create(campana=campana, usuario=usuario, rol_id="operador")
        return campana

    return _crear


@pytest.fixture
def conexion_app(transactional_db: None) -> Iterator[psycopg.Connection[Any]]:
    """Conexión directa a la base de pruebas con el rol de la aplicación (veta_app), sin el ORM."""
    ajustes = connection.settings_dict
    with psycopg.connect(
        host=ajustes["HOST"],
        port=ajustes["PORT"],
        dbname=ajustes["NAME"],
        user="veta_app",
        password=os.environ["VETA_APP_PASSWORD"],
        autocommit=True,
    ) as conexion:
        yield conexion


# --- Segundo factor (RT-04)


def token_totp(dispositivo: Any) -> str:
    """Código TOTP vigente de un dispositivo de prueba (lo que mostraría la app del teléfono)."""
    from django_otp.oath import totp

    codigo = totp(
        dispositivo.bin_key, dispositivo.step, dispositivo.t0, dispositivo.digits, dispositivo.drift
    )
    return str(codigo).zfill(dispositivo.digits)


@pytest.fixture
def operador(catalogos: None) -> tuple[Any, Any]:
    """Operador de prueba (staff y superusuario, como en la fase 1) con su dispositivo TOTP confirmado."""
    from django_otp.plugins.otp_totp.models import TOTPDevice

    usuario = get_user_model().objects.create_user(
        username="operador-prueba", password="contrasena-de-prueba-larga", is_staff=True, is_superuser=True
    )
    dispositivo = TOTPDevice.objects.create(user=usuario, name="telefono", confirmed=True)
    return usuario, dispositivo


@pytest.fixture
def cliente_verificado(client: Any, operador: tuple[Any, Any]) -> Any:
    """Cliente con sesión iniciada Y segundo factor verificado (como tras el login con TOTP)."""
    from django_otp import DEVICE_ID_SESSION_KEY

    usuario, dispositivo = operador
    client.force_login(usuario)
    sesion = client.session
    sesion[DEVICE_ID_SESSION_KEY] = dispositivo.persistent_id
    sesion.save()
    return client
