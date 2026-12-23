"""Suscriptores y tareas del motor de hallazgos (E5; ADR-015, ADR-025).

- `oro.indicadores_actualizados` corre las reglas de datos y `discurso.documentos_importados` las del
  discurso, en las campañas activas de **quien subió el paquete** y en su contexto (la seguridad por fila
  no deja a un proceso sin usuario recorrer todas las campañas). El suscriptor de indicadores se registra
  después del de `territorial` (orden de `INSTALLED_APPS`), así lee la vista ya refrescada.
  E10 (sesión 2): `discurso.lote_terminado` corre las del discurso en las campañas activas de **quien
  terminó el lote** de captura. `discurso.afirmacion_aprobada` (cada afirmación guardada) no las corre: solo
  refresca la lectura de entorno; un lote a medias no produce hallazgos hasta terminarse o hasta las 4:00.
- `correr_todas` (4:00) pone al día las demás campañas activas, cada una en el contexto de uno de sus miembros
  (decisión V de E4). `vigilar_todas` (4:30; antes `caducar_todas`) marca los hallazgos sin regla con
  información nueva o evidencia retirada: desde el 8 dic 2026 nada caduca por fecha.
- `oro.datos_citables_actualizados` (E5, sesión 2) corre las reglas de datos en las campañas activas de
  quien revisó o retiró un dato citable: así aparece o caduca su cifra titular.
- E11, sesión 3: `territorial.prioridad_actualizada` (al terminar un recálculo) corre la familia de gira en
  esa campaña, en su contexto y sin usuario, como el recálculo. Un lote terminado también la corre (la demanda
  ciudadana se captura en los lotes).
- Todo es idempotente: la conciliación no repite lo que ya está y la caducidad solo toma lo vigente.
"""

from datetime import date

from django.db import transaction
from django.utils import timezone

from veta.compartido.eventos import EventoDominio
from veta.hallazgos.aplicacion.motor import DATOS, DISCURSO, FAMILIAS, GIRA, correr_reglas
from veta.hallazgos.aplicacion.vigilancia import vigilar
from veta.ingesta.aplicacion import paquetes
from veta.plataforma.aplicacion import destinos, seguridad

from ..orm.repositorio_motor import RepositorioMotorOrm
from ..orm.repositorio_vigilancia import RepositorioVigilanciaOrm


def _correr_del_paquete(version_id: int, familias: tuple[str, ...]) -> list[int]:
    usuario = paquetes.usuario_que_registro(version_id)
    if usuario is None:
        return []
    campanas = destinos.campanas_activas_de(usuario)
    for campana_id in campanas:
        with seguridad.con_contexto(usuario, [campana_id]):
            correr_reglas(campana_id, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=familias)
    return campanas


def al_actualizar_indicadores(evento: EventoDominio) -> None:
    _correr_del_paquete(int(evento.carga["version_id"]), (DATOS,))


def al_actualizar_citables(evento: EventoDominio) -> None:
    usuario = evento.carga.get("usuario_id")
    if usuario is None:
        return
    for campana_id in destinos.campanas_activas_de(int(usuario)):
        with seguridad.con_contexto(int(usuario), [campana_id]):
            correr_reglas(campana_id, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DATOS,))


def al_importar_discurso(evento: EventoDominio) -> None:
    if evento.carga.get("estado") == "detenida":
        return
    _correr_del_paquete(int(evento.carga["version_id"]), (DISCURSO,))


def al_terminar_lote(evento: EventoDominio) -> None:
    usuario = evento.carga.get("usuario_id")
    if usuario is None:
        return
    for campana_id in destinos.campanas_activas_de(int(usuario)):
        with seguridad.con_contexto(int(usuario), [campana_id]):
            correr_reglas(
                campana_id, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DISCURSO, GIRA)
            )


def al_actualizar_prioridad(evento: EventoDominio) -> None:
    campana_id = int(evento.carga["campana_id"])
    with seguridad.con_contexto(None, [campana_id]):
        correr_reglas(campana_id, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(GIRA,))


def correr_todas(hoy: date | None = None) -> list[int]:
    hechas: list[int] = []
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        with seguridad.con_contexto(usuario, [campana_id]), transaction.atomic():
            correr_reglas(
                campana_id, repo=RepositorioMotorOrm(), hoy=hoy or timezone.localdate(), familias=FAMILIAS
            )
        hechas.append(campana_id)
    return hechas


def vigilar_todas() -> dict[int, list[int]]:
    """8 dic 2026: marca los hallazgos sin regla a los que les llegó información nueva o se les retiró
    evidencia, en todas las campañas activas con miembro; devuelve los marcados por campaña. Sustituye a la
    caducidad por fecha."""
    hechas: dict[int, list[int]] = {}
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        with seguridad.con_contexto(usuario, [campana_id]), transaction.atomic():
            marcas = vigilar(campana_id, repo=RepositorioVigilanciaOrm())
            hechas[campana_id] = [m.hallazgo_id for m in marcas]
    return hechas


def caducar_todas(hoy: date | None = None) -> dict[int, list[int]]:
    """Nombre anterior de la tarea programada (4:30): la caducidad por fecha ya no se aplica (8 dic 2026) y
    la tarea vigila. Se conserva para las bases que aún tienen programado este nombre."""
    return vigilar_todas()


def al_cotejar_cifras(evento: EventoDominio) -> None:
    """E8: al cambiar el estado de las cifras citadas, las reglas del discurso corren en las campañas activas
    (el cotejo no tiene usuario: lo dispara un paquete, un dato oficial nuevo o el comando)."""
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        with seguridad.con_contexto(usuario, [campana_id]), transaction.atomic():
            correr_reglas(
                campana_id, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DISCURSO,)
            )
