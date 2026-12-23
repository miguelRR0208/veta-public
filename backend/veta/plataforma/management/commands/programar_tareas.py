"""Programa (o actualiza) las tareas fijas de Django-Q2 de forma idempotente. Lo corre el servicio migrar."""

from datetime import datetime, time, timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone
from django_q.models import Schedule


def _siguiente(hora: time, dia: int | None = None) -> datetime:
    """La siguiente vez que el reloj local marca esa hora (y, si se da, ese día de la semana; lunes = 0)."""
    ahora = timezone.localtime()
    hoy = timezone.make_aware(datetime.combine(ahora.date(), hora))
    if dia is None:
        return hoy if hoy > ahora else hoy + timedelta(days=1)
    dias = (dia - ahora.weekday()) % 7
    siguiente = hoy + timedelta(days=dias)
    return siguiente if siguiente > ahora else siguiente + timedelta(days=7)


TAREAS = [
    {
        "name": "despachar_outbox",
        "func": "veta.plataforma.adaptadores.tareas.outbox.despachar_outbox",
        "schedule_type": Schedule.MINUTES,
        "minutes": 1,
    },
    {
        # M-08: registra los archivos de la carpeta de entrada que ya tienen ficha (módulo ingesta).
        "name": "revisar_entrada",
        "func": "veta.ingesta.adaptadores.tareas.entrada.revisar_entrada",
        "schedule_type": Schedule.MINUTES,
        "minutes": 5,
    },
    {
        # E6: planificador de fuentes (ingesta). Encola la revisión de cada conjunto que vence; si el equipo
        # estuvo apagado, en la primera vuelta salen todos los vencidos.
        "name": "planificar_revisiones",
        "func": "veta.ingesta.adaptadores.tareas.revision.planificar_revisiones",
        "schedule_type": Schedule.MINUTES,
        "minutes": 15,
    },
    {
        # E6, sesión 3: avisos de solicitudes de transparencia por vencer (M-07, ingesta).
        "name": "revisar_solicitudes",
        "func": "veta.ingesta.adaptadores.tareas.seguimiento.revisar_solicitudes",
        "schedule_type": Schedule.DAILY,
        "hora": time(7, 0),
    },
    {
        # E4 (decisión del 5 nov): cobertura de todas las campañas activas; si cambia, su evento recalcula.
        "name": "rehacer_coberturas",
        "func": "veta.gira.adaptadores.tareas.cobertura.rehacer_coberturas",
        "schedule_type": Schedule.DAILY,
        "hora": time(3, 0),
    },
    {
        # E4: segmentos, prioridad y escenarios de las campañas que no subieron el paquete de datos públicos.
        "name": "recalcular_campanas",
        "func": "veta.territorial.adaptadores.tareas.recalculo.recalcular_todas",
        "schedule_type": Schedule.DAILY,
        "hora": time(3, 30),
    },
    {
        # E5: reglas del motor de hallazgos en las campañas activas (después del recálculo).
        "name": "correr_reglas_hallazgos",
        "func": "veta.hallazgos.adaptadores.tareas.motor.correr_todas",
        "schedule_type": Schedule.DAILY,
        "hora": time(4, 0),
    },
    {
        # E5: era la caducidad por fecha. Desde el 8 dic 2026 vigila los hallazgos sin regla (información
        # nueva o evidencia retirada) y deja un aviso (IC-18). Conserva el nombre de la tarea programada.
        "name": "caducar_hallazgos",
        "func": "veta.hallazgos.adaptadores.tareas.motor.vigilar_todas",
        "schedule_type": Schedule.DAILY,
        "hora": time(4, 30),
    },
    # E6, sesión 4: respaldos cifrados (ADR-032). Diario de la base antes de los recálculos de las 3:00;
    # semanal (base y bronce) el domingo; prueba de restauración el lunes; vigilancia cada hora.
    {
        "name": "respaldar_diario",
        "func": "veta.plataforma.adaptadores.tareas.respaldos.respaldar_diario",
        "schedule_type": Schedule.DAILY,
        "hora": time(2, 0),
    },
    {
        "name": "respaldar_semanal",
        "func": "veta.plataforma.adaptadores.tareas.respaldos.respaldar_semanal",
        "schedule_type": Schedule.WEEKLY,
        "hora": time(2, 30),
        "dia": 6,  # domingo
    },
    {
        "name": "probar_restauracion",
        "func": "veta.plataforma.adaptadores.tareas.respaldos.probar_restauracion_tarea",
        "schedule_type": Schedule.WEEKLY,
        "hora": time(5, 0),
        "dia": 0,  # lunes
    },
    {
        "name": "vigilar_respaldos",
        "func": "veta.plataforma.adaptadores.tareas.respaldos.vigilar_respaldos",
        "schedule_type": Schedule.HOURLY,
    },
    # E10, sesión 3: cada hora revisa a qué campaña le toca su recolección del discurso (semanal por omisión,
    # lunes 5:00; el día y la hora se editan por campaña en el panel).
    {
        "name": "recolectar_discurso",
        "func": "veta.entorno.adaptadores.tareas.recoleccion.recolectar_programada",
        "schedule_type": Schedule.HOURLY,
    },
    # E10, sesión 4: la cola de transcripción se revisa cada 15 minutos en el clúster `transcriptor`; solo
    # trabaja dentro de la ventana nocturna (22:30 a 1:45 por omisión, en la semilla de parámetros).
    {
        "name": "transcribir_cola",
        "func": "veta.entorno.adaptadores.tareas.transcripcion.transcribir_cola",
        "schedule_type": Schedule.MINUTES,
        "minutes": 15,
        "cluster": "transcriptor",
    },
]


class Command(BaseCommand):
    help = "Programa las tareas fijas de VETA en Django-Q2 (idempotente)."

    def handle(self, *args: Any, **opciones: Any) -> None:
        for tarea in TAREAS:
            datos = dict(tarea)
            nombre = datos.pop("name")
            hora = datos.pop("hora", None)
            dia = datos.pop("dia", None)
            if isinstance(hora, time):
                datos["next_run"] = _siguiente(hora, dia if isinstance(dia, int) else None)
            _, creada = Schedule.objects.update_or_create(name=nombre, defaults=datos)
            self.stdout.write(f"{nombre}: {'programada' if creada else 'actualizada'}")
