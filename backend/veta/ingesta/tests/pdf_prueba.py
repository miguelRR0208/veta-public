"""PDF sintético para las pruebas de M-05: una tabla con líneas por página (pdfplumber la detecta por sus
líneas). Sin dependencias: el PDF se escribe a mano con sus tablas de referencias. Solo texto ASCII."""

from collections.abc import Sequence

ANCHO_CELDA = 150
ALTO_CELDA = 20
X0 = 50
Y_ARRIBA = 740


def _escapar(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _contenido(filas: Sequence[Sequence[str]]) -> bytes:
    columnas = max(len(f) for f in filas)
    abajo = Y_ARRIBA - ALTO_CELDA * len(filas)
    derecha = X0 + ANCHO_CELDA * columnas
    partes = ["0.5 w"]
    for i in range(len(filas) + 1):
        y = Y_ARRIBA - ALTO_CELDA * i
        partes.append(f"{X0} {y} m {derecha} {y} l S")
    for j in range(columnas + 1):
        x = X0 + ANCHO_CELDA * j
        partes.append(f"{x} {Y_ARRIBA} m {x} {abajo} l S")
    for i, fila in enumerate(filas):
        y = Y_ARRIBA - ALTO_CELDA * (i + 1) + 6
        for j, celda in enumerate(fila):
            x = X0 + ANCHO_CELDA * j + 4
            partes.append(f"BT /F1 9 Tf {x} {y} Td ({_escapar(celda)}) Tj ET")
    return "\n".join(partes).encode("ascii")


def pdf_con_tablas(paginas: Sequence[Sequence[Sequence[str]]]) -> bytes:
    """Un PDF con una tabla por página (cada tabla, una lista de filas de texto)."""
    objetos: list[bytes] = []
    n = len(paginas)
    # 1 catálogo, 2 páginas, 3 fuente; luego por página: página y contenido.
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objetos.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, filas in enumerate(paginas):
        contenido = _contenido(filas)
        objetos.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >>"
            f" /Contents {5 + 2 * i} 0 R >>".encode()
        )
        objetos.append(b"<< /Length %d >>\nstream\n" % len(contenido) + contenido + b"\nendstream")
    salida = bytearray(b"%PDF-1.4\n")
    posiciones = []
    for numero, cuerpo in enumerate(objetos, start=1):
        posiciones.append(len(salida))
        salida += f"{numero} 0 obj\n".encode() + cuerpo + b"\nendobj\n"
    inicio_xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    for posicion in posiciones:
        salida += f"{posicion:010d} 00000 n \n".encode()
    salida += (
        f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n".encode()
    )
    return bytes(salida)
