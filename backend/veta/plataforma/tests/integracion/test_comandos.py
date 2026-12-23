"""Integración: comandos crear_operador (QR del TOTP en la terminal) y crear_campana_demo."""

from io import StringIO
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django_otp.plugins.otp_totp.models import TOTPDevice

from veta.plataforma.adaptadores.orm.campana import Campana
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.management.commands import crear_campana_demo as demo


@pytest.fixture
def contrasena(monkeypatch: pytest.MonkeyPatch) -> str:
    valor = "una-contrasena-de-prueba-larga"
    monkeypatch.setattr("veta.plataforma.management.commands.crear_operador.getpass", lambda prompt="": valor)
    return valor


def _crear_operador(*args: str) -> str:
    salida = StringIO()
    call_command("crear_operador", *args, stdout=salida)
    return salida.getvalue()


def test_crear_operador_con_totp_confirmado_y_qr(catalogos: None, contrasena: str) -> None:
    _crear_operador("--usuario", "operador")
    u = get_user_model().objects.get(username="operador")
    assert u.is_staff and u.is_superuser and u.check_password(contrasena)
    dispositivo = TOTPDevice.objects.get(user=u)
    assert dispositivo.confirmed
    with contexto_seguridad(None, []):
        fila = BitacoraOrm.objects.get(accion_id="alta", objeto_tipo="usuario")
    assert fila.objeto_id == u.pk


def _lineas_del_qr(salida: str) -> list[str]:
    # La biblioteca dibuja con bloques y espacios de no separación (U+00A0).
    return [linea for linea in salida.splitlines() if linea and set(linea) <= set("█▀▄  ")]


def test_el_qr_sale_como_un_cuadro_y_no_caracter_por_linea(catalogos: None, contrasena: str) -> None:
    """Falla reportada el 3 nov: cada carácter del QR salía en su propia línea."""
    lineas = _lineas_del_qr(_crear_operador("--usuario", "operador"))
    assert len(lineas) >= 10, "el QR debe tener varias filas"
    anchos = {len(linea) for linea in lineas}
    assert len(anchos) == 1, "todas las filas del QR miden lo mismo"
    assert anchos.pop() >= 20, "cada fila trae el ancho completo del QR, no un solo carácter"
    # Medio bloque por módulo: el QR mide aproximadamente el doble de ancho que de alto en líneas.
    assert len(lineas) < len(lineas[0])


def test_muestra_la_clave_para_captura_manual_que_coincide_con_el_dispositivo(
    catalogos: None, contrasena: str
) -> None:
    import base64

    salida = _crear_operador("--usuario", "operador")
    clave = base64.b32encode(TOTPDevice.objects.get().bin_key).decode().rstrip("=")
    assert clave in salida.replace(" ", "")


def test_crear_operador_que_ya_existe_falla(catalogos: None, contrasena: str) -> None:
    _crear_operador("--usuario", "operador")
    with pytest.raises(CommandError, match="ya existe"):
        _crear_operador("--usuario", "operador")


def test_contrasenas_que_no_coinciden_o_debiles_se_rechazan(
    catalogos: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    respuestas = iter(["una-contrasena-de-prueba-larga", "otra-distinta-de-prueba"])
    monkeypatch.setattr(
        "veta.plataforma.management.commands.crear_operador.getpass", lambda prompt="": next(respuestas)
    )
    with pytest.raises(CommandError, match="no coinciden"):
        _crear_operador("--usuario", "operador")
    monkeypatch.setattr("veta.plataforma.management.commands.crear_operador.getpass", lambda prompt="": "123")
    with pytest.raises(CommandError):
        _crear_operador("--usuario", "operador")
    assert not get_user_model().objects.filter(username="operador").exists()


def test_nuevo_dispositivo_reemplaza_el_anterior(catalogos: None, contrasena: str) -> None:
    _crear_operador("--usuario", "operador")
    anterior = TOTPDevice.objects.get().key
    _crear_operador("--usuario", "operador", "--nuevo-dispositivo")
    assert TOTPDevice.objects.count() == 1
    assert TOTPDevice.objects.get().key != anterior


def _demo(*extra: str, salida: StringIO | None = None) -> None:
    call_command(
        "crear_campana_demo",
        "--operador",
        "operador",
        "--candidato",
        "candidato_a",
        "--partido",
        "partido_a",
        *extra,
        stdout=salida or StringIO(),
    )


def _papeles(operador_id: int) -> list[tuple[str, str, bool]]:
    from veta.plataforma.adaptadores.orm.campana import CampanaActor

    with contexto_seguridad(operador_id, []):
        pk = Campana.objects.values_list("pk", flat=True).get()
    with contexto_seguridad(operador_id, [pk]):
        filas = CampanaActor.objects.select_related("actor").order_by("actor__clave")
        return [(f.actor.clave, f.rol_id, f.activo) for f in filas]


def test_crear_campana_demo_con_candidato_partido_y_rivales_es_idempotente(
    catalogos: None, contrasena: str, actores_base: dict[str, int]
) -> None:
    _crear_operador("--usuario", "operador")
    salida = StringIO()
    _demo("--rivales", "rival_a", "--referentes", "referente_a", salida=salida)
    _demo("--rivales", "rival_a", "--referentes", "referente_a", salida=salida)
    u = get_user_model().objects.get(username="operador")
    with contexto_seguridad(u.pk, []):
        campanas = list(
            Campana.objects.values_list(
                "nombre", "cargo_id", "cve_ent", "anio_eleccion", "candidato_actor__clave"
            )
        )
        partido = Campana.objects.values_list("partido_actor__clave", flat=True).get()
    assert campanas == [(demo.NOMBRE, "gubernatura", "32", 2027, "candidato_a")]
    assert partido == "partido_a"
    assert _papeles(u.pk) == [
        ("candidato_a", "candidato", True),
        ("referente_a", "referente", True),
        ("rival_a", "rival", True),
    ]
    assert "ya existe" in salida.getvalue()


def test_crear_campana_demo_agrega_rivales_en_una_segunda_corrida(
    catalogos: None, contrasena: str, actores_base: dict[str, int]
) -> None:
    _crear_operador("--usuario", "operador")
    _demo()
    _demo("--rivales", "rival_a")
    u = get_user_model().objects.get(username="operador")
    assert ("rival_a", "rival", True) in _papeles(u.pk)


def test_crear_campana_demo_completa_la_campana_anterior_a_e2(
    catalogos: None, contrasena: str, actores_base: dict[str, int], crear_campana: Any
) -> None:
    _crear_operador("--usuario", "operador")
    u = get_user_model().objects.get(username="operador")
    crear_campana(demo.NOMBRE, miembros=(u,))  # como quedó en E0/E1: sin candidato ni partido
    _demo("--rivales", "rival_a")
    with contexto_seguridad(u.pk, []):
        assert Campana.objects.values_list("candidato_actor__clave", "partido_actor__clave").get() == (
            "candidato_a",
            "partido_a",
        )
    assert _papeles(u.pk) == [("candidato_a", "candidato", True), ("rival_a", "rival", True)]


def test_crear_campana_demo_sin_operador_falla(catalogos: None, actores_base: dict[str, int]) -> None:
    with pytest.raises(CommandError, match="no existe"):
        call_command(
            "crear_campana_demo",
            "--operador",
            "nadie",
            "--candidato",
            "candidato_a",
            "--partido",
            "partido_a",
            stdout=StringIO(),
        )


def test_crear_campana_demo_con_un_actor_inexistente_o_de_otro_tipo_falla(
    catalogos: None, contrasena: str, actores_base: dict[str, int]
) -> None:
    _crear_operador("--usuario", "operador")
    with pytest.raises(CommandError, match="actor_que_no_existe"):
        call_command(
            "crear_campana_demo",
            "--operador",
            "operador",
            "--candidato",
            "actor_que_no_existe",
            "--partido",
            "partido_a",
            stdout=StringIO(),
        )
    with pytest.raises(CommandError, match="contendiente"):
        call_command(
            "crear_campana_demo",
            "--operador",
            "operador",
            "--candidato",
            "partido_a",
            "--partido",
            "partido_a",
            stdout=StringIO(),
        )
    u = get_user_model().objects.get(username="operador")
    with contexto_seguridad(u.pk, []):
        assert Campana.objects.count() == 0


def test_crear_campana_demo_choca_con_otra_campana_activa(
    catalogos: None, contrasena: str, crear_campana: Any, crear_usuario: Any, actores_base: dict[str, int]
) -> None:
    crear_campana("Otra campaña", miembros=(crear_usuario("otro"),))
    _crear_operador("--usuario", "operador")
    with pytest.raises(CommandError, match="Ya existe otra campaña activa"):
        _demo()


def test_crear_campana_demo_puede_activar_la_recepcion_de_hallazgos_del_paquete(
    catalogos: None, contrasena: str, actores_base: dict[str, int]
) -> None:
    _crear_operador("--usuario", "operador")
    u = get_user_model().objects.get(username="operador")
    _demo()
    with contexto_seguridad(u.pk, []):
        assert Campana.objects.values_list("recibe_hallazgos_del_paquete", flat=True).get() is False
    salida = StringIO()
    _demo("--recibe-hallazgos", salida=salida)
    with contexto_seguridad(u.pk, []):
        assert Campana.objects.values_list("recibe_hallazgos_del_paquete", flat=True).get() is True
    assert "recepción de hallazgos" in salida.getvalue()
