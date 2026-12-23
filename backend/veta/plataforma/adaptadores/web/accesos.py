"""Accesos a la bitácora (RT-07): entrada, salida y entrada fallida.

En un acceso fallido no se guarda el usuario que se escribió (podría ser un correo u otro dato personal) ni,
por supuesto, la contraseña: solo el hecho y la IP.
"""

from typing import Any

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db import transaction
from django.http import HttpRequest

from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.dominio.bitacora import EntradaBitacora


def _ip(request: HttpRequest | None) -> str | None:
    return request.META.get("REMOTE_ADDR") if request is not None else None


def _registrar(resultado: str, usuario_id: int | None, request: HttpRequest | None) -> None:
    with transaction.atomic():
        BitacoraRepo().registrar(
            EntradaBitacora(
                accion="acceso",
                usuario_id=usuario_id,
                detalle={"resultado": resultado},
                ip=_ip(request),
            )
        )


def al_entrar(sender: Any, request: HttpRequest, user: Any, **kwargs: Any) -> None:
    _registrar("correcto", user.pk, request)


def al_salir(sender: Any, request: HttpRequest, user: Any, **kwargs: Any) -> None:
    _registrar("salida", getattr(user, "pk", None), request)


def al_fallar(sender: Any, credentials: Any, request: HttpRequest | None = None, **kwargs: Any) -> None:
    _registrar("fallido", None, request)


def conectar() -> None:
    user_logged_in.connect(al_entrar, dispatch_uid="veta_acceso_entrada")
    user_logged_out.connect(al_salir, dispatch_uid="veta_acceso_salida")
    user_login_failed.connect(al_fallar, dispatch_uid="veta_acceso_fallido")
