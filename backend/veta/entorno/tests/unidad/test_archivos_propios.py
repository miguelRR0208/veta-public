"""Archivos propios del operador (E10, sesión 4): formato, ficha, tamaño y datos personales.

Los datos personales de estas pruebas son inventados y no corresponden a ninguna persona.
"""

import csv
from datetime import date, timedelta
from pathlib import Path

import pytest

from veta.entorno.dominio import archivos as a
from veta.entorno.dominio.parametros import ParametrosRecoleccion, leer_parametros

BACKEND = Path(__file__).resolve().parents[4]
HOY = date(2026, 11, 9)

FIRMAS = {
    "mp3": b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 6,
    "m4a": b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 4,
    "mp4": b"\x00\x00\x00\x18ftypisom" + b"\x00" * 4,
    "wav": b"RIFF\x24\x00\x00\x00WAVEfmt ",
    "pdf": b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n",
    "docx": b"PK\x03\x04\x14\x00\x06\x00" + b"\x00" * 8,
    "txt": "Texto de la nota en español.".encode(),
}


@pytest.fixture(scope="module")
def p() -> ParametrosRecoleccion:
    with (BACKEND / "catalogos" / "discurso" / "parametros.csv").open(encoding="utf-8-sig", newline="") as f:
        return leer_parametros(csv.DictReader(f))


@pytest.fixture(scope="module")
def cat() -> a.CatalogosFicha:
    return a.CatalogosFicha(
        medios={1, 2}, tipos={"entrevista", "discurso"}, actores={"lalo"}, procedencias={"operador", "medio"}
    )


@pytest.mark.parametrize("ext", sorted(FIRMAS))
def test_formato_por_extension_y_firma(ext: str) -> None:
    esperado = a.CLASE_AUDIO if ext in a.AUDIO else a.CLASE_DOCUMENTO
    assert a.clase_de_archivo(f"Archivo.{ext.upper()}", FIRMAS[ext]) == esperado


def test_la_firma_debe_coincidir_con_la_extension() -> None:
    with pytest.raises(a.ArchivoInvalido):
        a.clase_de_archivo("entrevista.mp3", FIRMAS["pdf"])
    with pytest.raises(a.ArchivoInvalido):
        a.clase_de_archivo("nota.txt", b"\x00\x01binario")


def test_mp3_sin_etiqueta_por_su_marco() -> None:
    assert a.clase_de_archivo("x.mp3", b"\xff\xfb\x90\x64" + b"\x00" * 12) == a.CLASE_AUDIO


@pytest.mark.parametrize("nombre", sorted(f"datos.{e}" for e in a.HOJAS))
def test_las_hojas_de_calculo_van_por_m08(nombre: str) -> None:
    with pytest.raises(a.ArchivoInvalido) as error:
        a.clase_de_archivo(nombre, b"a,b,c\n")
    assert "M-08" in error.value.errores[0]


@pytest.mark.parametrize("nombre", ["programa.exe", "sin_extension", "foto.jpg"])
def test_formatos_no_admitidos(nombre: str) -> None:
    with pytest.raises(a.ArchivoInvalido):
        a.clase_de_archivo(nombre, b"\x00" * 16)


def test_tamano_por_clase(p: ParametrosRecoleccion) -> None:
    mb = 1024 * 1024
    a.revisar_tamano(a.CLASE_DOCUMENTO, p.max_mb_documento * mb, p)
    a.revisar_tamano(a.CLASE_AUDIO, p.max_mb_audio * mb, p)
    with pytest.raises(a.ArchivoInvalido):
        a.revisar_tamano(a.CLASE_DOCUMENTO, p.max_mb_documento * mb + 1, p)
    with pytest.raises(a.ArchivoInvalido):
        a.revisar_tamano(a.CLASE_AUDIO, p.max_mb_audio * mb + 1, p)
    with pytest.raises(a.ArchivoInvalido):
        a.revisar_tamano(a.CLASE_AUDIO, 0, p)


def _ficha(**cambios: object) -> a.EntradaFicha:
    base: dict[str, object] = {
        "medio_id": 1,
        "medio_nuevo": "",
        "fecha": HOY,
        "tipo": "entrevista",
        "actor": "lalo",
        "url": "https://ejemplo.mx/entrevista",
        "procedencia": "operador",
    }
    base.update(cambios)
    return a.EntradaFicha(**base)  # type: ignore[arg-type]


def test_ficha_completa(cat: a.CatalogosFicha) -> None:
    a.validar_ficha(_ficha(), cat, HOY)
    a.validar_ficha(_ficha(medio_id=None, medio_nuevo="Radio nueva", url=""), cat, HOY)


def test_ficha_incompleta_junta_todos_los_errores(cat: a.CatalogosFicha) -> None:
    mala = _ficha(medio_id=None, fecha=None, tipo="", actor="", procedencia="", url="ftp://x")
    with pytest.raises(a.ArchivoInvalido) as error:
        a.validar_ficha(mala, cat, HOY)
    campos = {x.split(":")[0] for x in error.value.errores}
    assert campos == {"medio", "fecha", "tipo", "actor", "procedencia", "url"}


def test_ficha_con_modelo_de_transcripcion(cat: a.CatalogosFicha) -> None:
    modelos = ("base", "small", "medium")
    a.validar_ficha(_ficha(modelo="medium"), cat, HOY, modelos=modelos)
    a.validar_ficha(_ficha(modelo=""), cat, HOY, modelos=modelos)  # vacío = el de por omisión
    with pytest.raises(a.ArchivoInvalido) as error:
        a.validar_ficha(_ficha(modelo="enorme"), cat, HOY, modelos=modelos)
    assert [x.split(":")[0] for x in error.value.errores] == ["modelo"]


def test_medio_se_muestra_con_su_nombre() -> None:
    from veta.entorno.adaptadores.orm.discurso import Medio

    assert str(Medio(clave="diario", nombre="Diario Uno")) == "Diario Uno"
    assert str(Medio(clave="tv", nombre="Canal X", es_propio=True)) == "Canal X (medio propio)"
    assert str(Medio(clave="r", nombre="Radio", por_clasificar=True)) == "Radio (por clasificar)"


def test_ficha_con_fecha_futura_o_dos_medios(cat: a.CatalogosFicha) -> None:
    with pytest.raises(a.ArchivoInvalido):
        a.validar_ficha(_ficha(fecha=HOY + timedelta(days=1)), cat, HOY)
    with pytest.raises(a.ArchivoInvalido):
        a.validar_ficha(_ficha(medio_nuevo="Otro"), cat, HOY)
    with pytest.raises(a.ArchivoInvalido):
        a.validar_ficha(_ficha(medio_id=99), cat, HOY)


# Inventados, con la forma de cada clave.
CURP = ["GOMA720315HZSNRD09", "PELJ850101MDFRPN04"]
CLAVE_ELECTOR = ["GMBNAD72031532H100"]
RFC = ["GOMA720315AB1"]


def test_documento_con_claves_personales_se_rechaza(p: ParametrosRecoleccion) -> None:
    texto = (
        "Lista: " + "; ".join(CURP + CURP[:1]) + ". Clave " + CLAVE_ELECTOR[0] + " y RFC " + RFC[0].lower()
    )
    motivos = a.datos_personales(texto, p)
    assert len(motivos) == 3
    assert f"{len(set(CURP))} CURP" in motivos[0]
    for m in motivos:  # el motivo nunca lleva el contenido
        assert not any(clave in m.upper() for clave in CURP + CLAVE_ELECTOR + RFC)


def test_lista_de_correos_o_telefonos_se_rechaza(p: ParametrosRecoleccion) -> None:
    correos = [f"persona{i}@ejemplo.mx" for i in range(p.max_correos_documento)]
    telefonos = [f"492 {100 + i} {1000 + i}" for i in range(p.max_telefonos_documento)]
    motivos = a.datos_personales(" ".join(correos + telefonos), p)
    assert len(motivos) == 2
    assert f"{len(correos)} correos" in motivos[0] and f"{len(telefonos)} teléfonos" in motivos[1]


def test_un_boletin_con_su_contacto_pasa(p: ParametrosRecoleccion) -> None:
    texto = (
        "El candidato presentó su propuesta para el campo en Fresnillo el 15 de octubre de 2026, con 1,250 "
        "productores. Contacto de prensa: prensa@ejemplo.mx, (492) 123-4567 o +52 492 765 4321."
    )
    assert a.datos_personales(texto, p) == []


def test_telefonos_con_distintas_formas_cuentan_una_vez(p: ParametrosRecoleccion) -> None:
    formas = ["4921234567", "492 123 4567", "(492) 123-4567", "+52 492 123 4567", "492.123.4567"]
    assert a._telefonos(" , ".join(formas)) == {"4921234567"}
