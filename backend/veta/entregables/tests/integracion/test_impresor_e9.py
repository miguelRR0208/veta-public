"""Integración: el reporte semanal y la ficha de rival impresos con Chromium (E9, sesión 4; ADR-007, RT-08).

Necesita la SPA compilada, como `test_impresor`. Datos con la forma de lo que arma la capa de aplicación, con
las secciones llenas (3 citas por sección y «y n más») y textos largos, para probar el peor caso:

- cada página lleva la marca de uso interno (RT-08);
- cada cita conserva su liga al original en el PDF (el criterio «cada cita abre su párrafo o minuto»);
- el PNG mide 390 px × 3 de ancho.
"""

import io

from pypdf import PdfReader

from veta.entregables.adaptadores.impresion.playwright import ANCHO_TELEFONO, ESCALA_PNG, ImpresorPlaywright
from veta.entregables.dominio.entregable import NOTA_CONVERSACION, TOPE_CONVERSACION

from .test_impresor import ENCABEZADO, LARGA, MARCA, _ancho_png, _pdf


def _conteo(n: int, propio: int = 0) -> dict[str, int]:
    return {"afirmaciones": n, "documentos": n, "medio_propio": propio, "independientes": n - propio}


def _cita(n: int) -> dict[str, object]:
    minuto = n % 2 == 0
    return {
        "clave": f"lote_009-{n:03d}",
        "actor": "Actor de prueba",
        "tipo": "ataque",
        "forma": "parafrasis",
        "texto": LARGA,
        "medio": "Medio de prueba con nombre largo",
        "medio_propio": False,
        "fecha": "2026-10-21",
        "localizador": "00:12:30" if minuto else f"§{n}",
        "enlace": f"https://www.youtube.com/watch?v=abc{n}&t=750"
        if minuto
        else f"https://medio.mx/nota-{n}#:~:text=En%20el%20municipio",
        "municipios": ["Municipio de prueba 1", "Municipio de prueba 2"],
        "verificacion": "por_verificar_fuente",
    }


CITAS = [_cita(n) for n in range(TOPE_CONVERSACION)]
COMUNES = {
    "formato": "pdf",
    "encabezado": ENCABEZADO,
    "fuentes": [f"Medio: Medio {i}" for i in range(8)],
    "estimado": False,
}
REPORTE = {
    **COMUNES,
    "tipo": "reporte_semanal",
    "titulo": "Reporte semanal · del 19 de octubre de 2026 al 25 de octubre de 2026",
    "semana": {"inicio": "2026-10-19", "fin": "2026-10-25"},
    "nota": NOTA_CONVERSACION,
    "base": _conteo(61, 6),
    "candidato": {
        "actor": "Actor A",
        "dicen_de": _conteo(12, 2),
        "por_actor": [{"actor": f"Actor {i}", **_conteo(4)} for i in range(3)],
        "por_tipo": {"ataque": 8, "diagnostico": 4},
        "citas": CITAS,
        "citas_mas": 9,
        "dice": _conteo(20, 3),
    },
    "alertas": [
        {
            "alcance": "municipal",
            "dimension": "sobre",
            "sujeto": "Actor A",
            "municipio": f"Municipio {i}",
            "inicio": "2026-09-28",
            "fin": "2026-10-25",
            "conteo": 6,
            "previos": [1, 2],
            "promedio": "1.5",
            "medio_propio": 1,
        }
        for i in range(TOPE_CONVERSACION)
    ],
    "alertas_mas": 4,
    "regla_alerta": {"umbral": "2", "semanas_previas": 2, "minimo": 3, "semanas_municipio": 4},
    "hallazgos": [],
    "hallazgos_mas": 0,
    "rivales": [
        {
            "actor": f"Rival {i}",
            "dice": _conteo(15, 1),
            "temas": [{"tema": "Agua", "afirmaciones": 5}],
            "ataques": [{"blanco": "gobierno estatal", "afirmaciones": 4}],
            "defensas": [],
            "citas": CITAS,
            "citas_mas": 12,
        }
        for i in range(4)
    ],
    "propuestas": [],
    "propuestas_mas": 0,
    "encuestas": [],
}


def _ligas(contenido: bytes) -> list[str]:
    uris = []
    for pagina in PdfReader(io.BytesIO(contenido)).pages:
        for anotacion in pagina.get("/Annots") or []:
            accion = anotacion.get_object().get("/A") or {}
            if "/URI" in accion:
                uris.append(str(accion["/URI"]))
    return uris


def test_el_reporte_lleva_la_marca_en_cada_pagina_y_las_ligas_al_original() -> None:
    contenido = ImpresorPlaywright().imprimir(REPORTE, "pdf")
    paginas = _pdf(contenido)
    assert all(MARCA in p for p in paginas)
    assert "Lo que se dice de Actor A" in paginas[0]
    citadas = {str(c["enlace"]) for c in CITAS}
    assert citadas <= set(_ligas(contenido))


def test_el_reporte_en_png_mide_390_px_por_tres() -> None:
    contenido = ImpresorPlaywright().imprimir({**REPORTE, "formato": "png"}, "png")
    assert _ancho_png(contenido) == ANCHO_TELEFONO * ESCALA_PNG


def test_la_ficha_de_rival_se_imprime_con_su_marca() -> None:
    ficha = {
        **COMUNES,
        "tipo": "ficha_rival",
        "titulo": "Ficha de rival · Rival 1",
        "actor": "Rival 1",
        "candidato": "Actor A",
        "periodo": {"inicio": "2026-08-13", "fin": "2026-11-11"},
        "nota": NOTA_CONVERSACION,
        "comparabilidad": {
            "comparable": False,
            "texto": "Comparación desigual: las fuentes no son las mismas.",
        },
        "fuerza": [],
        "dice": _conteo(15, 1),
        "por_tipo": {"ataque": 8},
        "ataques": [],
        "defensas": [],
        "encuadres": [],
        "citas": CITAS,
        "citas_mas": 12,
        "giras": {"total": 0, "municipios": [], "municipios_mas": 0, "con_fecha_de_publicacion": 0},
        "anuncios": [],
        "propuestas": {"total": 0, "por_concrecion": {}, "por_consolidar": 0, "ejemplos": [], "mas": 0},
        "temas": [],
        "hallazgos": [],
        "hallazgos_mas": 0,
    }
    paginas = _pdf(ImpresorPlaywright().imprimir(ficha, "pdf"))
    assert all(MARCA in p for p in paginas) and "Fuerza electoral" in paginas[0]
    assert (
        _ancho_png(ImpresorPlaywright().imprimir({**ficha, "formato": "png"}, "png"))
        == ANCHO_TELEFONO * ESCALA_PNG
    )
