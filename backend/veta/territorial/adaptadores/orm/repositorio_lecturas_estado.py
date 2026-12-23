"""Repositorio de las oraciones de lectura de «Mi estado» (`oro.estado_lectura`; E13, sesión 6)."""

from datetime import datetime

from veta.territorial.aplicacion.lecturas_estado import Duenio, LecturaGuardada, LecturaNueva

from .estado import EstadoLectura, EstadoTarjeta, EstadoTema


def _duenio(fila: EstadoLectura) -> Duenio:
    if fila.tema is not None:
        return ("tema", fila.tema.clave)
    if fila.tarjeta is None:  # la base no lo permite (estado_lectura_de_tema_o_tarjeta)
        raise ValueError(f"La oración {fila.pk} no es de un tema ni de una tarjeta")
    return ("tarjeta", fila.tarjeta.clave)


def _guardada(fila: EstadoLectura) -> LecturaGuardada:
    return LecturaGuardada(
        id=fila.pk,
        duenio=_duenio(fila),
        periodo=fila.periodo,
        texto=fila.texto,
        valores={str(k): str(v) for k, v in (fila.valores or {}).items()},
        revisada=fila.revisada_en is not None,
        vigente=fila.vigente,
    )


class RepositorioLecturasOrm:
    def vigentes(self, cvegeo: str) -> dict[Duenio, LecturaGuardada]:
        filas = EstadoLectura.objects.filter(cvegeo=cvegeo, vigente=True).select_related("tema", "tarjeta")
        return {_duenio(f): _guardada(f) for f in filas}

    def lectura(self, lectura_id: int) -> LecturaGuardada | None:
        fila = EstadoLectura.objects.select_related("tema", "tarjeta").filter(pk=lectura_id).first()
        return _guardada(fila) if fila is not None else None

    def crear(self, nueva: LecturaNueva, usuario_id: int | None) -> int:
        tipo, clave = nueva.duenio
        fila = EstadoLectura.objects.create(
            tema=EstadoTema.objects.get(clave=clave) if tipo == "tema" else None,
            tarjeta=EstadoTarjeta.objects.get(clave=clave) if tipo == "tarjeta" else None,
            cvegeo=nueva.cvegeo,
            periodo=nueva.periodo,
            cifra=nueva.cifra,
            cifra_texto=nueva.cifra_texto,
            etiqueta=nueva.etiqueta,
            texto_generado=nueva.texto,
            texto=nueva.texto,
            valores=nueva.valores,
            creado_por=usuario_id,
            actualizado_por=usuario_id,
        )
        return int(fila.pk)

    def retirar(self, lectura_id: int, usuario_id: int | None) -> None:
        EstadoLectura.objects.filter(pk=lectura_id).update(vigente=False, actualizado_por=usuario_id)

    def revisar(self, lectura_id: int, texto: str, usuario_id: int | None, ahora: datetime) -> None:
        EstadoLectura.objects.filter(pk=lectura_id).update(
            texto=texto, revisada_por=usuario_id, revisada_en=ahora, actualizado_por=usuario_id
        )
