"""Lectura de las semillas de la recolección (`backend/catalogos/discurso/`).

Es el único lugar que sabe dónde están los archivos; el dominio recibe su contenido ya leído.

Cierre de E8: las semillas con datos reales de actores (actores, búsquedas, vínculos, registro legislativo,
escenarios, ligas de cifras y vocabularios) viven fuera del repositorio, en `VETA_PRIVADO_DIR`
(`semillas/discurso/`). Si ahí existe el archivo, se usa ese; si no, la plantilla ficticia del repositorio.
"""

import csv
import re
from collections.abc import Mapping
from pathlib import Path

from django.conf import settings

from veta.entorno.aplicacion.sembrar_recoleccion import Semillas
from veta.entorno.aplicacion.sembrar_verificacion import SemillasVerificacion
from veta.entorno.dominio import captura_encuestas, propuestas_encuesta, temas_trayectoria
from veta.entorno.dominio import semillas as reglas
from veta.entorno.dominio import semillas_verificacion as verificacion
from veta.entorno.dominio.anonimizacion import ReglasAnonimizacion, leer_reglas
from veta.entorno.dominio.fragmentos import normalizar
from veta.entorno.dominio.parametros import ParametrosRecoleccion, leer_parametros
from veta.entorno.dominio.sitl import RegistroLegislativo
from veta.entorno.dominio.texto import reglas_de_limpieza


def carpeta() -> Path:
    return Path(settings.BASE_DIR) / "catalogos" / "discurso"


def carpeta_privada() -> Path | None:
    """`semillas/discurso/` de la carpeta privada, si está configurada."""
    privado = getattr(settings, "VETA_PRIVADO_DIR", None)
    return Path(privado) / "semillas" / "discurso" if privado else None


def ruta(nombre: str, base: Path | None = None) -> Path:
    """Con `base`, esa carpeta; si no, la privada cuando trae el archivo y, si no, la del repositorio."""
    if base is not None:
        return base / nombre
    privada = carpeta_privada()
    if privada is not None and (privada / nombre).is_file():
        return privada / nombre
    return carpeta() / nombre


def leer_csv(nombre: str, base: Path | None = None) -> list[dict[str, str]]:
    with ruta(nombre, base).open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def leer_texto(nombre: str, base: Path | None = None) -> str:
    return ruta(nombre, base).read_text(encoding="utf-8")


def parametros(base: Path | None = None) -> ParametrosRecoleccion:
    return leer_parametros(leer_csv("parametros.csv", base))


def reglas_anonimizacion(base: Path | None = None) -> ReglasAnonimizacion:
    return leer_reglas(leer_csv("anonimizacion.csv", base))


def limpieza(base: Path | None = None) -> list[re.Pattern[str]]:
    return reglas_de_limpieza(leer_texto("limpieza.txt", base))


def columnas(base: Path | None = None) -> list[str]:
    """Nombres de columnas de opinión, normalizados (como los compara el prototipo)."""
    return [normalizar(f["nombre"]) for f in leer_csv("columnas.csv", base) if f.get("nombre")]


def vocabulario_publico(base: Path | None = None) -> list[str]:
    return reglas.vocabulario(leer_texto("vocabulario_publico.txt", base))


def semillas(base: Path | None = None, municipios: Mapping[str, str] | None = None) -> Semillas:
    """Con `municipios` (cvegeo → nombre), también las búsquedas de demanda por municipio y tema (E11)."""
    medios = reglas.medios(leer_csv("medios.csv", base))
    demanda = (
        reglas.busquedas_demanda(leer_csv("busquedas_demanda.csv", base), municipios)
        if municipios and ruta("busquedas_demanda.csv", base).is_file()
        else []
    )
    return Semillas(
        actores=reglas.actores(leer_csv("actores.csv", base)),
        medios=medios,
        temas=reglas.temas(leer_csv("temas.csv", base)),
        # E9: opcional (una carpeta de semillas anterior no lo trae).
        sectores=reglas.sectores(leer_csv("sectores.csv", base))
        if ruta("sectores.csv", base).is_file()
        else [],
        busquedas=reglas.busquedas(leer_csv("busquedas.csv", base), leer_csv("terminos_wp.csv", base), medios)
        + demanda,
    )


def registros_legislativos(base: Path | None = None) -> dict[str, RegistroLegislativo]:
    """{clave: registro} de `registro_legislativo.csv` (IC-11). Clave = `<actor>-<legislatura>`."""
    salida = {}
    for f in leer_csv("registro_legislativo.csv", base):
        if not f.get("actor", "").strip():
            continue
        r = RegistroLegislativo(
            actor=f["actor"].strip(),
            legislatura=f["legislatura"].strip().upper(),
            base_url=f["base_url"].strip(),
            sufijo=f["sufijo"].strip().lower(),
            dipt=int(f["dipt"]),
            apellido_gaceta=f.get("apellido_gaceta", "").strip(),
            nombre_gaceta=f.get("nombre_gaceta", "").strip(),
            ids_prototipo=f.get("ids_prototipo", "").strip().lower() == "si",
        )
        salida[r.clave] = r
    return salida


def semillas_verificacion(base: Path | None = None) -> SemillasVerificacion:
    """Semillas del verificador de cifras y de las series de encuestas (E8)."""
    return SemillasVerificacion(
        ligas=verificacion.ligas(leer_csv("cifras_indicadores.csv", base)),
        periodos=verificacion.periodos(leer_csv("periodos_nombrados.csv", base)),
        escenarios=verificacion.escenarios(leer_csv("escenarios_encuesta.csv", base)),
        metricas=verificacion.metricas(leer_csv("metricas_serie.csv", base)),
        vinculos=verificacion.vinculos(leer_csv("vinculos_actores.csv", base)),
        casas=captura_encuestas.leer_casas(leer_csv("casas_encuestadoras.csv", base)),
        # Sesión 9: opcional (una carpeta de semillas sin encuestas no la trae).
        postulaciones=verificacion.postulaciones(
            leer_csv("postulaciones_encuesta.csv", base)
            if ruta("postulaciones_encuesta.csv", base).is_file()
            else []
        ),
    )


def reglas_deteccion(base: Path | None = None) -> captura_encuestas.ReglasDeteccion:
    """Términos y umbrales del detector de posibles encuestas y tamaño máximo del estudio (E8, sesión 4)."""
    return captura_encuestas.leer_reglas(leer_csv("deteccion_encuestas.csv", base))


def periodos_no_declarados(base: Path | None = None) -> list[str]:
    return verificacion.no_declarados(leer_texto("periodos_no_declarados.txt", base))


def reglas_propuestas(base: Path | None = None) -> list[dict[str, str]]:
    """Alias, frases de métrica, exclusiones y parámetros de las propuestas de números (E8, sesión 6)."""
    return leer_csv("propuestas_encuesta.csv", base)


def reglas_temas_trayectoria(base: Path | None = None) -> list[temas_trayectoria.ReglaTema]:
    """Reglas de palabras que dan tema a los registros de trayectoria (E8, sesión 7; UI-08)."""
    return temas_trayectoria.leer_reglas(leer_csv("temas_trayectoria.csv", base))


def equivalencias_temas_fuente(base: Path | None = None) -> dict[str, str]:
    """Etiqueta del tema de una fuente oficial → tema del catálogo del discurso (contrato 1.4)."""
    return temas_trayectoria.leer_equivalencias(leer_csv("temas_fuente.csv", base))


def piso_propuestas(base: Path | None = None) -> propuestas_encuesta.Piso:
    """El piso de la medición de las propuestas contra los resultados registrados (E8, sesión 6)."""
    return propuestas_encuesta.leer_piso(leer_csv("medicion_propuestas.csv", base))
