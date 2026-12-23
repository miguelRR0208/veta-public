"""Unidad: el arreglo hexagonal del procesador Banxico (E7, corrección posterior a la Sesión 2).

Diseño vigente (ronda 1 del cierre de E7, el que hace pasar import-linter 10/10): territorial
registra en compartido un proveedor perezoso del mapa serie → municipio (lo lee de su propio ORM
al procesar) e ingesta registra el procesador en su propio ready() y lo resuelve desde compartido.
Ningún módulo importa adaptadores del otro (contrato de módulos de import-linter, regla 2:
ingesta solo usa plataforma; lo demás va por eventos). La puerta pura vive en compartido, que
está debajo de todos los módulos.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
BANXICO = BACKEND / "veta/ingesta/adaptadores/conjuntos/banxico.py"
INGESTA_APPS = BACKEND / "veta/ingesta/apps.py"
TERRITORIAL_APPS = BACKEND / "veta/territorial/apps.py"
COMPARTIDO = BACKEND / "veta/compartido/equivalencias.py"
TERRITORIAL_DOMINIO = BACKEND / "veta/territorial/dominio/equivalencias.py"


def _imports(texto: str) -> list[str]:
    return [linea for linea in texto.splitlines() if linea.strip().startswith(("import ", "from "))]


def test_banxico_no_importa_nada_de_territorial() -> None:
    texto = BANXICO.read_text(encoding="utf-8")
    assert not [linea for linea in _imports(texto) if "territorial" in linea]
    assert "EquivalenciaClave" not in texto


def test_ingesta_registra_el_procesador_banxico_solo_por_el_proveedor_de_compartido() -> None:
    texto = INGESTA_APPS.read_text(encoding="utf-8")
    # El procesador se importa de sus propios adaptadores, nunca de territorial.
    assert "from .adaptadores.conjuntos.banxico import CONJUNTO_REMESAS, ProcesadorBanxico" in texto
    assert not [linea for linea in _imports(texto) if "territorial" in linea]
    # Y se registra resolviendo el mapa por el proveedor de compartido, no desde otro módulo.
    assert "from veta.compartido.equivalencias import proveedor_equivalencias" in texto
    assert "proveedor = proveedor_equivalencias()" in texto
    assert (
        "procesadores.registrar(CONJUNTO_REMESAS, ProcesadorBanxico(equivalencias=_equivalencias_banxico))"
        in texto
    )


def test_territorial_registra_el_proveedor_de_equivalencias_desde_su_propio_orm() -> None:
    texto = TERRITORIAL_APPS.read_text(encoding="utf-8")
    assert "registrar_proveedor_equivalencias" in texto
    assert "EquivalenciaClave" in texto  # territorial lee su propio ORM
    assert 'sistema="banxico"' in texto
    # Territorial no registra el procesador ni importa adaptadores de ingesta (solo su aplicación).
    assert "ProcesadorBanxico" not in texto
    assert "CONJUNTO_REMESAS" not in texto
    assert not [linea for linea in _imports(texto) if "ingesta.adaptadores" in linea]


def test_la_puerta_vive_en_compartido_y_territorial_la_reexporta() -> None:
    assert "def exigir_equivalencias" in COMPARTIDO.read_text(encoding="utf-8")
    assert "compartido.equivalencias import" in TERRITORIAL_DOMINIO.read_text(encoding="utf-8")
