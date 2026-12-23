"""Crea el usuario del operador con su segundo factor (RT-04) y muestra el QR del TOTP en la terminal.

Uso (dentro del contenedor web):
    docker compose exec web python manage.py crear_operador --usuario <nombre>
    docker compose exec web python manage.py crear_operador --usuario <nombre> --nuevo-dispositivo

La contraseña se pide dos veces sin mostrarse. El QR contiene el secreto del TOTP: se escanea con la app del
teléfono y no se comparte ni se fotografía. Nada de esto queda en registros ni en la bitácora.
"""

import base64
import io
from getpass import getpass
from typing import Any

import qrcode
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice

from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.dominio.bitacora import EntradaBitacora


def dibujar_qr(contenido: str) -> str:
    """El QR completo como texto. Se arma en memoria y se escribe de una vez: la salida de los comandos de
    Django agrega un salto de línea en cada escritura, y la biblioteca escribe carácter por carácter
    (falla del 3 nov 2026)."""
    qr = qrcode.QRCode(border=2)
    qr.add_data(contenido)
    buffer = io.StringIO()
    qr.print_ascii(out=buffer, invert=True)
    return buffer.getvalue()


def clave_manual(clave_binaria: bytes) -> str:
    """Clave del TOTP en base32 (la que piden las apps al capturarla a mano), en grupos de 4."""
    texto = base64.b32encode(clave_binaria).decode().rstrip("=")
    return " ".join(texto[i : i + 4] for i in range(0, len(texto), 4))


class Command(BaseCommand):
    help = "Crea el operador (staff) con TOTP y muestra el código QR en la terminal."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--usuario", required=True)
        parser.add_argument(
            "--nuevo-dispositivo", action="store_true", help="Reemplaza el TOTP de un usuario existente"
        )

    def handle(self, *args: Any, **opciones: Any) -> None:
        modelo = get_user_model()
        nombre = opciones["usuario"]
        existente = modelo.objects.filter(username=nombre).first()
        if existente and not opciones["nuevo_dispositivo"]:
            raise CommandError(f"El usuario {nombre} ya existe; usa --nuevo-dispositivo para cambiar su TOTP")
        if existente is None and opciones["nuevo_dispositivo"]:
            raise CommandError(f"El usuario {nombre} no existe")

        with contexto_seguridad(None, []):
            if existente is None:
                usuario = self._crear_usuario(modelo, nombre)
                accion, objeto = "alta", "usuario"
            else:
                usuario = existente
                accion, objeto = "cambio", "usuario"
            TOTPDevice.objects.filter(user=usuario).delete()
            dispositivo = TOTPDevice.objects.create(user=usuario, name="telefono", confirmed=True)
            BitacoraRepo().registrar(
                EntradaBitacora(
                    accion=accion,
                    objeto_tipo=objeto,
                    objeto_id=usuario.pk,
                    detalle={"segundo_factor": "totp_nuevo"},
                )
            )

        self.stdout.write(f"Operador {nombre} listo. Escanea este código con tu app de autenticación:\n")
        self.stdout.write(dibujar_qr(dispositivo.config_url))
        self.stdout.write(
            "Si la terminal no muestra bien el código, captura esta clave a mano en la app "
            "(tipo: basada en tiempo, 6 dígitos):\n"
            f"  {clave_manual(dispositivo.bin_key)}\n"
        )
        self.stdout.write(
            "No compartas ni fotografíes el código ni la clave: son el secreto del segundo factor."
        )

    def _crear_usuario(self, modelo: Any, nombre: str) -> Any:
        contrasena = getpass("Contraseña: ")
        if getpass("Repite la contraseña: ") != contrasena:
            raise CommandError("Las contraseñas no coinciden")
        candidato = modelo(username=nombre)
        try:
            validate_password(contrasena, user=candidato)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        with transaction.atomic():
            return modelo.objects.create_user(
                username=nombre, password=contrasena, is_staff=True, is_superuser=True
            )
