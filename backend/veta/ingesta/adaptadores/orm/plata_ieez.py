"""Plata de los cómputos por casilla del IEEZ (I-131, I-132): una fila por acta de casilla, 2021 y 2024.

Las columnas de votos cambian entre elecciones y hojas, así que van en `votos` (jsonb) con el encabezado
original como llave: `{"PAN": 120, "PVEM_MORENA": 15, "CAND_IND_1": null}`. Una celda vacía (`null`) es una
opción que no compitió en esa demarcación; «Ilegible» se guarda como 0 y la fila lleva la marca
`valor_ilegible` en esa columna. Leer los encabezados como opciones de boleta y partidos es trabajo de
territorial al pasar a oro.

`cvegeo` es la entidad (`32`): el municipio no se puede tomar del archivo (la clave del IEEZ no es la del
INEGI y en 2024 solo viene el nombre); se asigna en oro desde la sección del marco (Plan, «E3 en curso»).
`fila_origen` combina la hoja y la fila de Excel: `hoja × 100 000 + fila` (la hoja 1 empieza en 100 001).
"""

from django.db import models

from .plata_mg2025 import FilaConjunto


class ComputoCasillaIeez(FilaConjunto):
    proceso = models.TextField()  # 2020-2021 o 2023-2024
    cargo = models.TextField()  # gubernatura, diputacion o ayuntamiento
    hoja = models.TextField()
    fila_hoja = models.IntegerField()  # fila de Excel dentro de la hoja
    distrito_local = models.IntegerField(null=True)
    municipio_ieez = models.TextField()  # nombre tal como lo publica el IEEZ
    id_municipio_ieez = models.IntegerField(null=True)  # clave propia del IEEZ (2021); no es la del INEGI
    seccion = models.IntegerField(null=True)  # vacía en VOTOMEX y voto anticipado
    tipo_casilla = models.TextField()  # tal cual, sin espacios sobrantes: «B», «C», «Contigua 3»
    id_casilla = models.IntegerField(null=True)
    ext_contigua = models.IntegerField(null=True)
    id_tipo_candidatura = models.IntegerField(null=True)
    principio = models.TextField()  # mr o rp (acta de representación proporcional de una especial)
    anulada = models.BooleanField(default=False)
    lista_nominal = models.IntegerField(null=True)
    total_votos = models.IntegerField(null=True)
    estatus_acta = models.TextField(null=True)  # noqa: DJ001  nulo = el archivo no lo publica (2024)
    instalada = models.BooleanField(null=True)
    votos = models.JSONField()

    class Meta:
        db_table = 'plata"."ieez_computo_casilla'
        ordering = ["version", "fila_origen"]
        constraints = [
            models.UniqueConstraint(fields=["carga", "fila_origen"], name="ieez_computo_casilla_unica")
        ]

    def __str__(self) -> str:
        return f"{self.cargo} {self.proceso}, sección {self.seccion}, {self.tipo_casilla}"
