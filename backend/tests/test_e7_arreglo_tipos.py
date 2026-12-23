"""Unidad: el arreglo del `NameError: TIPOS` al importar el ORM territorial (E7, Sesión 3).

En Python, el cuerpo de una clase anidada (`Meta`) NO ve los nombres del cuerpo de la clase
exterior: `UnidadEspacial` definía `TIPOS` en su cuerpo y su `Meta` usaba `tipo__in=TIPOS`,
y `CruceEspacial` hacía lo mismo con `METODOS`. Al importar el módulo, Django fallaba con
`NameError` y ningún comando arrancaba (lo encontró Lamama con `cargar_fuentes`).

El arreglo: las tuplas viven a nivel de módulo (`TIPOS_UNIDAD_ESPACIAL`,
`METODOS_CRUCE_ESPACIAL`), las clases las exponen como `TIPOS`/`METODOS` y cada `Meta`
usa el nombre de módulo. Este test es estático (lee el archivo) porque el arnés local no
tiene Django; la comprobación real es `python manage.py check` en Docker.
"""

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
TERRITORIO = BACKEND / "veta/territorial/adaptadores/orm/territorio.py"


def _metas(arbol: ast.Module) -> list[ast.ClassDef]:
    metas = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ClassDef) and nodo.name == "Meta":
            metas.append(nodo)
    return metas


def test_las_tuplas_viven_a_nivel_de_modulo() -> None:
    arbol = ast.parse(TERRITORIO.read_text(encoding="utf-8"))
    asignadas = {
        nodo.targets[0].id: nodo.value
        for nodo in arbol.body
        if isinstance(nodo, ast.Assign) and isinstance(nodo.targets[0], ast.Name)
    }
    tupla_tipos = asignadas["TIPOS_UNIDAD_ESPACIAL"]
    tupla_metodos = asignadas["METODOS_CRUCE_ESPACIAL"]
    assert isinstance(tupla_tipos, ast.Tuple) and isinstance(tupla_metodos, ast.Tuple)
    assert [e.value for e in tupla_tipos.elts if isinstance(e, ast.Constant)] == [
        "acuifero",
        "nucleo_agrario",
        "cobertura_movil",
        "otro",
    ]
    assert [e.value for e in tupla_metodos.elts if isinstance(e, ast.Constant)] == [
        "interseccion_area",
        "punto_en_poligono",
    ]


def test_ningun_meta_usa_tipos_o_metodos_desnudos() -> None:
    """Dentro de `class Meta` no puede aparecer `TIPOS` ni `METODOS` desnudos: el cuerpo
    de la clase anidada no ve los nombres del cuerpo de la clase exterior."""
    arbol = ast.parse(TERRITORIO.read_text(encoding="utf-8"))
    metas = _metas(arbol)
    assert len(metas) == 7  # una por cada modelo del archivo
    for meta in metas:
        nombres = {n.id for n in ast.walk(meta) if isinstance(n, ast.Name)}
        assert "TIPOS" not in nombres, ast.dump(meta)
        assert "METODOS" not in nombres, ast.dump(meta)


def test_las_clases_siguen_exponiendo_tipos_y_metodos() -> None:
    arbol = ast.parse(TERRITORIO.read_text(encoding="utf-8"))
    clases = {n.name: n for n in arbol.body if isinstance(n, ast.ClassDef)}
    tipos = next(
        n
        for n in clases["UnidadEspacial"].body
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "TIPOS"
    )
    metodos = next(
        n
        for n in clases["CruceEspacial"].body
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "METODOS"
    )
    assert isinstance(tipos.value, ast.Name) and tipos.value.id == "TIPOS_UNIDAD_ESPACIAL"
    assert isinstance(metodos.value, ast.Name) and metodos.value.id == "METODOS_CRUCE_ESPACIAL"


def test_los_meta_usan_los_nombres_de_modulo() -> None:
    texto = TERRITORIO.read_text(encoding="utf-8")
    assert "tipo__in=TIPOS_UNIDAD_ESPACIAL" in texto
    assert "metodo__in=METODOS_CRUCE_ESPACIAL" in texto
