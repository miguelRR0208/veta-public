"""Integración: el resumen informativo impreso con Chromium (E11, sesión 3; RF-M2-03, ADR-007, RT-08).

Necesita la SPA compilada, como `test_impresor`. Datos con la forma de lo que arma la capa de aplicación, con
**todos los topes llenos** y textos largos (el peor caso): (e) cabe en una carta, lleva la marca de uso
interno (g) y el rótulo de la fecha de la nota (f), y su PNG mide 390 px × 3 de ancho.
"""

from veta.entregables.adaptadores.impresion.playwright import ANCHO_TELEFONO, ESCALA_PNG, ImpresorPlaywright
from veta.entregables.dominio.entregable import (
    NOTA_DEMANDA,
    TOPE_ACTORES_INFORMATIVO,
    TOPE_CITABLES,
    TOPE_CITAS_INFORMATIVO,
    TOPE_TEMAS_INFORMATIVO,
    TOPE_VISITAS_INFORMATIVO,
    palabras_de_agenda,
)

from .test_impresor import ENCABEZADO, FRASE, LARGA, MARCA, _ancho_png, _pdf

INFORMATIVO = {
    "tipo": "resumen_informativo",
    "titulo": "Resumen informativo · Sombrerete",
    "formato": "pdf",
    "encabezado": ENCABEZADO,
    "fuentes": [f"INEGI · Conjunto {i} · corte 15 de marzo de 2025" for i in range(6)]
    + ["Medio: El Sol de Zacatecas", "Medio: Medio de prueba con nombre largo"],
    "estimado": True,
    "municipio": {"cvegeo": "32042", "nombre": "Sombrerete", "cabecera": "Sombrerete"},
    "basicos": {
        "poblacion": {
            "indicador": "Población total",
            "valor": "65241",
            "unidad": "personas",
            "periodo": "2025",
            "fuente": "INEGI · Encuesta Intercensal 2025 · corte 15 de marzo de 2025",
        },
        "superficie_km2": "3608.3",
        "localidades": 311,
    },
    "electoral": {
        "eleccion": "Diputación local 2024",
        "ganador": "MORENA",
        "porcentaje_ganador": "0.4123",
        "segmento": "recuperable",
        "porcentaje_campana": "0.3311",
        "estimado": True,
        "incompleto": False,
        "fuente": "IEEZ · Cómputos distritales 2024 · publicada el 9 de junio de 2024",
    },
    "prioridad": {
        "lugar": 12,
        "total": 58,
        "indice": "64.7",
        "cobertura": "solo_de_palabra",
        "candidato": "Actor A",
    },
    "citables": [
        {
            "tema": f"Tema con nombre largo {i}",
            "frase": FRASE,
            "fuente": "INEGI · Encuesta Intercensal 2025",
            "periodo": "2025",
        }
        for i in range(TOPE_CITABLES)
    ],
    "citables_mas": 3,
    "sin_cifra": [f"Tema estatal {i}" for i in range(8)],
    "discurso": {
        "afirmaciones": 87,
        "documentos": 41,
        "medio_propio": 9,
        "primera": "2026-02-01",
        "ultima": "2026-11-10",
        "actores": [
            {"actor": f"Actor con nombre largo {i}", "afirmaciones": 30 - i, "medio_propio": i}
            for i in range(TOPE_ACTORES_INFORMATIVO)
        ],
        "actores_mas": 3,
        "temas": [
            {"tema": f"Tema del discurso {i}", "afirmaciones": 20 - i} for i in range(TOPE_TEMAS_INFORMATIVO)
        ],
        "temas_mas": 6,
        "citas": [
            {
                "actor": "Actor con nombre largo 0",
                "texto": LARGA,
                "forma": "cita_directa" if i == 0 else "parafrasis",
                "tipo": "diagnostico",
                "medio": "Medio de prueba con nombre largo",
                "medio_propio": i == 1,
                "fecha": "2026-11-10",
                "localizador": f"§{i + 3}",
                "enlace": f"https://medio.mx/nota-{i}#:~:text=En%20el%20municipio",
            }
            for i in range(TOPE_CITAS_INFORMATIVO)
        ],
        "citas_mas": 85,
    },
    "demanda": {
        "meses": 12,
        "desde": "2025-11-12",
        "hasta": "2026-11-12",
        "documentos": 17,
        "medio_propio": 4,
        "temas": [
            {"tema": f"Tema de demanda largo {i}", "documentos": 9 - i, "medio_propio": 1}
            for i in range(TOPE_TEMAS_INFORMATIVO)
        ],
        "temas_mas": 4,
        "nota": NOTA_DEMANDA,
    },
    "visitas": {
        "actor": "Actor A",
        "total": 9,
        "con_fecha_de_nota": 4,
        "ultima": {"fecha": "2026-05-04", "fecha_es_publicacion": True, "dias": 192},
        "recientes": [
            {
                "fecha": f"2026-0{5 - i}-04",
                "fecha_es_publicacion": i % 2 == 0,
                "tipo": "evento_publico",
                "medio": "Medio de prueba con nombre largo",
                "medio_propio": i == 1,
                "temas": ["Agua", "Seguridad", "Campo"],
            }
            for i in range(TOPE_VISITAS_INFORMATIVO)
        ],
        "recientes_mas": 6,
    },
}


def test_e_el_resumen_informativo_lleno_cabe_en_una_carta() -> None:
    paginas = _pdf(ImpresorPlaywright().imprimir(INFORMATIVO, "pdf"))
    assert len(paginas) == 1, f"ocupa {len(paginas)} páginas"
    texto = paginas[0]
    assert MARCA in texto and "Equipo de gira" in texto  # (g)
    assert "fecha de la nota" in texto  # (f)
    assert "Lo que se pide" in texto and "no encuesta" in texto  # (c)
    assert palabras_de_agenda(texto) == []  # (b) sobre lo impreso


def test_el_png_vertical_mide_390_px_por_tres() -> None:
    contenido = ImpresorPlaywright().imprimir({**INFORMATIVO, "formato": "png"}, "png")
    assert _ancho_png(contenido) == ANCHO_TELEFONO * ESCALA_PNG
