"""Unidad: metadatos del INEGI para prellenar la ficha (E6, sesión 3). La forma de los textos es la de los
paquetes reales; los datos de contacto son ficticios y se comprueba que nunca se leen (R9)."""

import io
import zipfile
from pathlib import Path

from veta.ingesta.adaptadores.archivos.metadatos import metadatos_de_paquete
from veta.ingesta.dominio.metadatos import de_texto, de_xml

LICENCIA = "Términos de Libre Uso de la Información del INEGI https://www.inegi.org.mx/inegi/terminos.html"
TEXTO = "\n".join(
    [
        "Identifier:",
        "Title: Marco Geoestadístico, 2025.",
        "Description: el Marco Geoestadístico, 2025, en su versión por AGEE.",
        "Modified: 2025-07-31",
        "Publisher: Instituto Nacional de Estadística y Geografía-INEGI.",
        "Mbox: contacto@ejemplo.invalid",
        f"License: {LICENCIA}",
        "ContactPoint: Datos: Persona Ficticia, Teléfono. 000 000 0000.",
        "Temporal: 2024-10-31.",
        "AccrualPeriodicity: Irregular.",
        "Distribution: https://www.inegi.org.mx/temas/mg/#descargas",
    ]
)
XML = (
    '<?xml version = "1.0" encoding = "ISO-8859-1"?>\n<Metadata><MD_DataIdentification>'
    "<title>Localidades amanzanadas 2023. 320010001 (APOZOL).</title>"
    "<CI_Date><date>2023-10-02</date><dateType>1. Creación</dateType><date>2023-12-15</date>"
    "<dateType>2. Publicación: Indicador</dateType></CI_Date>"
    "<CI_ResponsibleParty_individualName>Persona Ficticia</CI_ResponsibleParty_individualName>"
    "<CI_ResponsibleParty_voice>000 000 0000</CI_ResponsibleParty_voice>"
    "<CI_OnlineResource_linkage>https://www.inegi.org.mx/</CI_OnlineResource_linkage>"
    "</MD_DataIdentification></Metadata>"
)


def test_texto_solo_llaves_permitidas() -> None:
    assert de_texto(TEXTO) == {
        "version": "Marco Geoestadístico, 2025",
        "fecha_publicacion": "2025-07-31",
        "licencia": LICENCIA,
        "fecha_corte": "2024-10-31",
        "url_origen": "https://www.inegi.org.mx/temas/mg/#descargas",
    }
    leido = " ".join(de_texto(TEXTO).values())
    assert "Ficticia" not in leido and "000 000" not in leido and "@" not in leido


def test_xml_titulo_publicacion_y_enlace_sin_responsable() -> None:
    assert de_xml(XML) == {
        "version": "Localidades amanzanadas 2023. 320010001 (APOZOL)",
        "fecha_publicacion": "2023-12-15",
        "url_origen": "https://www.inegi.org.mx/",
    }


def test_paquete_zip_con_codificaciones_reales(tmp_path: Path) -> None:
    for nombre, miembro, crudo in (
        ("mg.zip", "metadatos/metadato_mg_2025.txt", TEXTO.encode("cp1252")),
        ("loc.zip", "x/metadatos/vla.xml", XML.encode("utf-16")),
    ):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            z.writestr(miembro, crudo)
        (tmp_path / nombre).write_bytes(buffer.getvalue())
    assert metadatos_de_paquete(tmp_path / "mg.zip")["fecha_corte"] == "2024-10-31"
    assert metadatos_de_paquete(tmp_path / "loc.zip")["fecha_publicacion"] == "2023-12-15"
    (tmp_path / "roto.zip").write_bytes(b"no es zip")
    assert metadatos_de_paquete(tmp_path / "roto.zip") == {}
    assert metadatos_de_paquete(tmp_path / "nada.csv") == {}
