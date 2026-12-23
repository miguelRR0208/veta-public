"""Adaptador vacío del puerto de propuesta de campos (E10, sesión 2).

En la fase 1 la captura es solo humana (R7): este adaptador no propone nada. Para conectar un modelo local
(Ollama) o una API gratuita con texto público, se escribe otro adaptador con el mismo método; cada uso se
registra en `operacion.uso_ia` (RT-12) y lo propuesto se muestra marcado para que el operador lo revise.
"""

from veta.entorno.puertos.captura import CampoPropuesto


class SinPropuesta:
    def proponer(self, texto_fragmento: str, tipo_documento: str) -> list[CampoPropuesto]:
        return []
