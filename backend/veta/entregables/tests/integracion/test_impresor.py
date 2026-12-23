"""Integración: el impresor con Chromium sobre la vista de impresión compilada (E5, sesión 3; ADR-007).

Necesita la SPA compilada (`pnpm build`; en desarrollo, `frontend/dist`, montada en web y worker; en la
imagen, `backend/spa`). Sin base de datos: los datos tienen la forma de lo que arma la capa de aplicación,
con los topes del resumen llenos y textos largos, para probar el peor caso.

- El resumen municipal lleno cabe en una carta y lleva la marca de uso interno y el destinatario.
- Su PNG mide 390 px × 3 de ancho (no hay desplazamiento horizontal: se lee en el teléfono sin acercar).
- Un diagnóstico de 58 municipios ocupa varias páginas y cada una lleva la marca (RT-08).
"""

import io
import re
import struct
from datetime import date

import pytest
from django.conf import settings
from pypdf import PdfReader

from veta.entregables.adaptadores.impresion.playwright import ANCHO_TELEFONO, ESCALA_PNG, ImpresorPlaywright
from veta.entregables.dominio.entregable import (
    NOTA_R10,
    TOPE_CITABLES,
    TOPE_DESTACADOS,
    TOPE_HALLAZGOS,
    TOPE_PRIORIDAD,
    marca,
)

if not (settings.VETA_SPA_DIR / "imprimir.html").is_file():  # pragma: no cover - depende del entorno
    pytest.fail(
        f"Falta {settings.VETA_SPA_DIR}/imprimir.html: compila la SPA (pnpm build) antes de las pruebas",
        pytrace=False,
    )

HOY = date(2026, 11, 5)
MARCA = marca("Campaña de prueba", HOY)
ENCABEZADO = {
    "campana": "Campaña de prueba",
    "fecha": HOY.isoformat(),
    "fecha_texto": "5 de noviembre de 2026",
    "marca": MARCA,
    "destinatario": "Equipo de gira",
}
# Textos del largo de los reales, por lo alto: explicación de un destacado, frase citable y oración.
EXPLICACION = (
    "Lugar 1 de 58 en el estado: 75.7 % de las viviendas tiene internet, frente a 70.2 % en Zacatecas "
    "(más alto es mejor)."
)
FRASE = (
    "El internet en las viviendas de Sombrerete pasó de 48.1 % en 2020 a 75.7 % en 2025 (INEGI, Encuesta "
    "Intercensal 2025)."
)
LARGA = (
    "En el municipio la proporción de viviendas con internet es de 75.7 %, la más alta del estado, y subió "
    "27.6 puntos desde 2020, cuando era de 48.1 %; la de computadora sigue por debajo del promedio estatal."
)


def _hallazgo(n: int) -> dict[str, object]:
    return {
        "hallazgo_id": f"r-{n}",
        "oracion": f"{LARGA} Hallazgo {n}.",
        "tipo": "Extremo en el estado",
        "confianza": "alta",
        "caducidad": "2027-05-04",
        "marcas": ["estimado"],
        "citas": [f"El Sol de Zacatecas · publicada el 3 de octubre de 2026 · §{n + 10}"],
        "citas_mas": 3,
    }


RESUMEN_LLENO = {
    "tipo": "resumen_municipal",
    "titulo": "Resumen municipal · Sombrerete",
    "formato": "pdf",
    "encabezado": ENCABEZADO,
    "fuentes": [f"INEGI · Conjunto {i} · corte 15 de marzo de 2025" for i in range(6)]
    + ["Medio: El Sol de Zacatecas"],
    "estimado": True,
    "municipio": {"cvegeo": "32042", "nombre": "Sombrerete", "cabecera": "Sombrerete"},
    "basicos": {
        "poblacion": {
            "indicador": "Población total",
            "valor": "63665",
            "unidad": "personas",
            "periodo": "2025",
        },
        "superficie_km2": "3555.4",
        "localidades": 412,
    },
    "destacados": [
        {
            "indicador": f"Indicador de prueba {i}",
            "regla": "extremo_alto",
            "explicacion": EXPLICACION,
            "marcas": ["estimado"],
        }
        for i in range(TOPE_DESTACADOS)
    ],
    "destacados_mas": 7,
    "citables": [{"tema": f"Tema {i}", "frase": FRASE} for i in range(TOPE_CITABLES)],
    "citables_mas": 2,
    "hallazgos": [_hallazgo(n) for n in range(TOPE_HALLAZGOS)],
    "hallazgos_mas": 9,
    "electoral": {
        "eleccion": "Ayuntamiento 2024",
        "ganador": "PRI",
        "porcentaje_ganador": "0.412",
        "segmento": "disputa",
        "porcentaje_campana": "0.399",
        "estimado": True,
        "incompleto": False,
    },
}


def _pdf(contenido: bytes) -> list[str]:
    assert contenido.startswith(b"%PDF-")
    return [re.sub(r"\s+", " ", p.extract_text() or "") for p in PdfReader(io.BytesIO(contenido)).pages]


def _ancho_png(contenido: bytes) -> int:
    assert contenido[:8] == b"\x89PNG\r\n\x1a\n"
    return int(struct.unpack(">I", contenido[16:20])[0])


def test_el_resumen_municipal_lleno_cabe_en_una_carta_con_la_marca() -> None:
    paginas = _pdf(ImpresorPlaywright().imprimir(RESUMEN_LLENO, "pdf"))
    assert len(paginas) == 1, f"el resumen ocupa {len(paginas)} páginas"
    assert MARCA in paginas[0] and "Para: Equipo de gira" in paginas[0]
    assert "Resumen municipal · Sombrerete" in paginas[0]
    assert "Página 1 de 1" in paginas[0]


def test_el_png_vertical_mide_390_px_por_tres_sin_desplazamiento_horizontal() -> None:
    contenido = ImpresorPlaywright().imprimir({**RESUMEN_LLENO, "formato": "png"}, "png")
    assert _ancho_png(contenido) == ANCHO_TELEFONO * ESCALA_PNG


def test_el_diagnostico_de_58_municipios_lleva_la_marca_en_cada_pagina() -> None:
    municipios = [
        {
            "cvegeo": f"32{n:03d}",
            "nombre": f"Municipio de prueba {n}",
            "segmento": ("base", "disputa", "recuperable", "perdida")[n % 4],
            "indice": str(100 - n),
            "componente": "oportunidad",
            "cobertura": "solo_de_paso",
            "estimado": n % 7 == 0,
            "incompleto": False,
        }
        for n in range(1, 59)
    ]
    datos = {
        "tipo": "diagnostico",
        "titulo": "Diagnóstico territorial",
        "formato": "pdf",
        "encabezado": ENCABEZADO,
        "fuentes": ["IEEZ · Cómputos 2024"],
        "estimado": True,
        "nota": NOTA_R10,
        "segmentos": {"base": 15, "disputa": 15, "recuperable": 14, "perdida": 14, "sin_segmento": 0},
        "prioritarios": municipios[:TOPE_PRIORIDAD],
        "municipios": municipios,
        "pesos": {"oportunidad": "40", "peso_electoral": "25", "necesidad": "20", "deficit_atencion": "15"},
        "total": 58,
    }
    paginas = _pdf(ImpresorPlaywright().imprimir(datos, "pdf"))
    assert len(paginas) > 1
    assert all(MARCA in p for p in paginas)
    assert all(f"de {len(paginas)}" in p for p in paginas)
    assert "Municipio de prueba 58" in " ".join(paginas)


def test_la_pagina_no_sale_a_la_red() -> None:
    impresor = ImpresorPlaywright()
    pedidas: list[str] = []

    class Ruta:
        def __init__(self, url: str) -> None:
            self.request = type("P", (), {"url": url})()

        def abort(self) -> None:
            pedidas.append("abortada")

        def fulfill(self, **opciones: object) -> None:
            pedidas.append(str(opciones.get("status", 200)))

    impresor._servir(Ruta("https://ejemplo.com/rastreo.js"))  # type: ignore[arg-type]
    impresor._servir(Ruta("http://impresion.veta/static/spa/../../etc/passwd"))  # type: ignore[arg-type]
    impresor._servir(Ruta("http://impresion.veta/static/spa/imprimir.html"))  # type: ignore[arg-type]
    assert pedidas == ["abortada", "404", "200"]
