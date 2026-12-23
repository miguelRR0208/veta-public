"""Puertos de la recolección (E10): lo que los casos de uso necesitan guardar o leer."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

from veta.entorno.dominio.fragmentos import Fragmento
from veta.entorno.dominio.prensa import Descarga, PiezaEncontrada
from veta.entorno.dominio.semillas import SemillaBusqueda, SemillaMedio, SemillaSector, SemillaTema
from veta.ingesta.aplicacion.red import ArchivoGuardado


class RepositorioSemillas(Protocol):
    def asegurar_busqueda(self, semilla: SemillaBusqueda, actor_id: int | None, activa: bool) -> bool:
        """Crea la búsqueda si no existe (por mecanismo, sitio y consulta). Devuelve si la creó. Las de
        municipio y tema (E11) no tienen actor: llevan municipio y tema."""
        ...

    def asegurar_medio(self, semilla: SemillaMedio, propio_de_id: int | None) -> bool:
        """Crea el medio si no hay uno con su clave ni con su dominio, sin versión (alta en VETA). No toca los
        existentes. Devuelve si lo creó."""
        ...

    def asegurar_tema(self, semilla: SemillaTema) -> bool:
        """Crea el tema de discurso si no existe, sin versión. Devuelve si lo creó."""
        ...

    def asegurar_sector(self, semilla: SemillaSector) -> bool:
        """Crea el sector si no existe (E9); no toca lo editado en el panel. Devuelve si lo creó."""
        ...


class FuentePrensa(Protocol):
    """IC-09 (sesión 3): Google News y WordPress por el cliente HTTP común. Las fallas de red llegan como
    `ErrorRed`; un dominio bloqueado, como `AccesoDetenido` (ver `ingesta.aplicacion.red`)."""

    def buscar_google_news(self, consulta: str, desde: date, hasta: date) -> list[PiezaEncontrada]: ...

    def resolver_google_news(self, enlace: str) -> str:
        """URL del medio; cadena vacía si no se pudo (la nota queda `sin_url`)."""
        ...

    def buscar_wordpress(
        self, sitio: str, medio: str, termino: str, desde: date, hasta: date
    ) -> list[PiezaEncontrada]:
        """Lanza `PrensaBloqueada` si el sitio niega el acceso."""
        ...

    def descargar(self, url: str) -> Descarga: ...

    def extraer(self, html: bytes | str, url: str) -> str:
        """Cuerpo de la nota (trafilatura con los parámetros del prototipo), sin limpiar."""
        ...


# --------------------------------------------------------------------------- corrida de prensa (sesión 3)


@dataclass(frozen=True)
class BusquedaActiva:
    id: int
    mecanismo: str
    consulta: str
    sitio: str | None
    tipo: str = "actor"
    cvegeo: str | None = None  # las de municipio y tema (E11), que rotan por semana


@dataclass(frozen=True)
class MedioConocido:
    id: int
    clave: str
    nombre: str
    dominio: str | None
    es_propio: bool
    lectura_automatica: bool | None  # False = medio marcado como bloqueado: va a la cola de lectura manual


@dataclass(frozen=True)
class PiezaPorLeer:
    id: int
    doc_id: str
    mecanismo: str
    url: str
    enlace_agregador: str
    estado_texto: str
    intentos: int
    texto_ruta: str | None  # WordPress: el cuerpo llegó con la búsqueda


@dataclass(frozen=True)
class CrudoParaDepurar:
    doc_id: str
    mecanismo: str
    titulo: str
    url: str
    medio: str
    medio_propio: bool
    fecha_publicacion: str
    estado_texto: str
    origen_texto: str | None
    texto_ruta: str | None
    # Ya entró con texto a un lote: su texto de plata no se toca (decisión 2 de la sesión 2). Un titular
    # suelto en un lote no congela: cuando llega el texto, la nota entra con él a otro lote.
    congelado: bool
    fragmentos_congelados: tuple[str, ...] = ()
    palabras_congeladas: int = 0


@dataclass(frozen=True)
class TextoPlata:
    doc_id: str
    palabras: int
    tipo_pieza: str | None  # None en video y archivos propios
    relevancia: dict[str, dict[str, Any]]
    grupo_boletin: str | None
    es_representante: bool
    copias: int
    medios_copia: tuple[str, ...]
    derivada_de: str | None
    contencion_derivada: float | None
    lineas_plantilla: int
    personas_anonimizadas: int
    por_revisar: tuple[dict[str, Any], ...]
    fragmentos: tuple[Fragmento, ...] = field(default_factory=tuple)


class RepositorioRecoleccion(Protocol):
    def busquedas_activas(self) -> list[BusquedaActiva]: ...

    def medios(self) -> list[MedioConocido]: ...

    def medio_por_clasificar(self, nombre: str) -> MedioConocido:
        """El medio con esa clave; si no existe, lo crea «por clasificar» (sin versión: alta de VETA)."""
        ...

    def registrar_pieza(
        self,
        pieza: PiezaEncontrada,
        *,
        doc_id: str,
        busqueda_id: int,
        medio_id: int | None,
        version_id: int,
        original: ArchivoGuardado | None,
    ) -> bool:
        """Alta en `bronce.documento_crudo` (o solo su puente con la búsqueda si ya existía). Devuelve si es
        nueva."""
        ...

    def por_leer(self, estados: Sequence[str], max_intentos: int) -> list[PiezaPorLeer]: ...

    def guardar_lectura(
        self,
        crudo_id: int,
        *,
        estado: str,
        nota: str,
        intentos: int,
        url: str | None = None,
        medio_id: int | None = None,
        robots: bool | None = None,
        original: ArchivoGuardado | None = None,
    ) -> None: ...

    def encolar_lectura_manual(self, max_intentos: int) -> int:
        """Pone en la cola (pendiente) las notas bloqueadas, sin URL, con texto corto o con error tras agotar
        los intentos. Lo descartado o no recuperable no vuelve. Devuelve cuántas entraron."""
        ...

    def para_depurar(self) -> list[CrudoParaDepurar]: ...

    def guardar_plata(self, textos: Sequence[TextoPlata]) -> None:
        """Escribe el texto de plata y sus fragmentos con la versión de la corrida que trajo la pieza."""
        ...


# --------------------------------------------------------------------------- cola de lectura manual


@dataclass(frozen=True)
class NotaEnCola:
    id: int
    doc_id: str
    estado: str
    en_lote_abierto: str | None  # lote abierto donde está la nota, si está en uno
    en_lote_cerrado: bool
    capturas: int  # afirmaciones y señales vigentes de la nota en su lote


class RepositorioLecturaManual(Protocol):
    def nota(self, lectura_id: int) -> NotaEnCola | None: ...

    def pegar(self, lectura_id: int, original: ArchivoGuardado, usuario_id: int | None) -> None:
        """La nota pasa a `pegada` y su pieza a texto `manual` (origen «manual»); el medio no cambia (R8)."""
        ...

    def cerrar(
        self, lectura_id: int, estado: str, motivo_tipo: str, motivo: str, usuario_id: int | None
    ) -> None: ...

    def sacar_de_lote(self, lectura_id: int) -> None:
        """Quita la nota de su lote abierto (sin capturas) para que vuelva a leerse con el texto nuevo."""
        ...
