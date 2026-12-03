"""Tabla de vencimientos en Excel.

Las columnas se ubican por el texto de su encabezado (fila 1), no por su posición,
así que el usuario puede mover columnas o agregar columnas propias sin romper nada.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .computo import Vencimiento
from .modelos import DocumentoExtraido

HOJA = "Vencimientos"

COLUMNAS = [
    ("Vencimiento", 13),
    ("Días naturales restantes", 11),
    ("Estatus", 13),
    ("Responsable", 16),
    ("Revisar", 9),
    ("Actuación", 42),
    ("Expediente", 18),
    ("Oficio", 20),
    ("Contribuyente", 28),
    ("Autoridad", 30),
    ("Tipo de documento", 32),
    ("Medio de notificación", 16),
    ("Fecha de notificación", 13),
    ("Surte efectos", 13),
    ("Días hábiles", 8),
    ("Calendario", 10),
    ("Fundamento", 26),
    ("Motivos de revisión", 60),
    ("Resumen", 60),
    ("Confianza", 10),
    ("Archivo", 30),
    ("ID", 14),
    ("Procesado", 17),
]
# Posición de cada columna en un Excel NUEVO. Para un Excel existente se usa mapa_columnas().
COL = {nombre: i + 1 for i, (nombre, _) in enumerate(COLUMNAS)}

ROJO = PatternFill("solid", fgColor="F8D7DA")
AMARILLO = PatternFill("solid", fgColor="FFF3CD")
GRIS = PatternFill("solid", fgColor="E2E3E5")
NARANJA = PatternFill("solid", fgColor="FFD8A8")
ENCABEZADO = PatternFill("solid", fgColor="1F3864")

SUFIJO_ERROR = "ERR"
LIMITE_CELDA = 32_767  # máximo de caracteres que admite una celda de Excel


def _texto_seguro(texto: str) -> str:
    """Quita caracteres de control que Excel no acepta y recorta al límite de una celda."""
    texto = ILLEGAL_CHARACTERS_RE.sub(" ", texto)
    if len(texto) > LIMITE_CELDA:
        aviso = " […texto recortado]"
        texto = texto[: LIMITE_CELDA - len(aviso)] + aviso
    return texto


def _escribir(ws, fila: int, columna: int, valor):
    """Escribe un valor. Los textos siempre se guardan como texto, nunca como fórmula
    (un texto como "=== URGENTE ===" o "=HYPERLINK(...)" no se ejecuta)."""
    if isinstance(valor, str):
        valor = _texto_seguro(valor)
    c = ws.cell(row=fila, column=columna, value=valor)
    if isinstance(valor, str):
        c.data_type = "s"
    return c


class ExcelIncompatible(Exception):
    """El Excel existe pero no tiene la hoja o las columnas que el sistema necesita."""


def mapa_columnas(ws) -> dict[str, int]:
    """Número de columna de cada encabezado conocido, leído de la fila 1."""
    mapa: dict[str, int] = {}
    for celda in ws[1]:
        if isinstance(celda.value, str):
            nombre = celda.value.strip()
            if nombre and nombre not in mapa:
                mapa[nombre] = celda.column
    faltan = [n for n, _ in COLUMNAS if n not in mapa]
    if faltan:
        raise ExcelIncompatible(
            "Al Excel de vencimientos le faltan estas columnas en la fila 1: " + ", ".join(faltan) + ". "
            "Puedes mover columnas o agregar columnas propias, pero no cambies ni borres los encabezados del sistema."
        )
    return mapa


def _hoja(wb: Workbook, ruta: Path):
    if HOJA not in wb.sheetnames:
        raise ExcelIncompatible(
            f"No se encontró la hoja '{HOJA}' en {Path(ruta).name}. Si la renombraste, regrésale ese nombre."
        )
    return wb[HOJA]


def validar(ruta: Path) -> None:
    """Revisa, antes de procesar, que un Excel existente tenga la hoja y las columnas necesarias."""
    ruta = Path(ruta)
    if ruta.exists():
        mapa_columnas(_hoja(load_workbook(ruta), ruta))


def _crear(ruta: Path) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = HOJA
    for nombre, ancho in COLUMNAS:
        c = ws.cell(row=1, column=COL[nombre], value=nombre)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = ENCABEZADO
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(COL[nombre])].width = ancho
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNAS))}1"

    dv = DataValidation(type="list", formula1='"Pendiente,Presentado,No aplica"', allow_blank=True)
    ws.add_data_validation(dv)
    est = get_column_letter(COL["Estatus"])
    dv.add(f"{est}2:{est}5000")

    v = get_column_letter(COL["Vencimiento"])
    rango = f"A2:{get_column_letter(len(COLUMNAS))}5000"
    activo = f'AND(${v}2<>"",${est}2<>"Presentado",${est}2<>"No aplica")'
    ws.conditional_formatting.add(rango, FormulaRule(formula=[f'OR(${est}2="Presentado",${est}2="No aplica")'], fill=GRIS, stopIfTrue=True))
    ws.conditional_formatting.add(rango, FormulaRule(formula=[f"AND({activo},${v}2-TODAY()<=3)"], fill=ROJO, stopIfTrue=True))
    ws.conditional_formatting.add(rango, FormulaRule(formula=[f"AND({activo},${v}2-TODAY()<=7)"], fill=AMARILLO, stopIfTrue=True))
    _asegurar_formato_sin_fecha(ws, COL)
    wb.save(ruta)
    return wb


def _formula_sin_fecha(mapa: dict[str, int] | None = None) -> str:
    mapa = mapa or COL
    v = get_column_letter(mapa["Vencimiento"])
    est = get_column_letter(mapa["Estatus"])
    act = get_column_letter(mapa["Actuación"])
    return f'AND(${v}2="",${act}2<>"",${est}2<>"Presentado",${est}2<>"No aplica")'


def _asegurar_formato_sin_fecha(ws, mapa: dict[str, int]) -> None:
    """Pinta de naranja los renglones pendientes sin fecha de vencimiento.
    También se agrega a Excel creados antes de este cambio."""
    formula = _formula_sin_fecha(mapa)
    for cf in ws.conditional_formatting:
        for regla in cf.rules:
            if formula in (regla.formula or []):
                return
    rango = f"A2:{get_column_letter(max(ws.max_column, max(mapa.values())))}5000"
    ws.conditional_formatting.add(rango, FormulaRule(formula=[formula], fill=NARANJA, stopIfTrue=True))


def _abrir(ruta: Path):
    """Abre (o crea) el Excel y devuelve (libro, hoja, mapa de columnas)."""
    if not ruta.exists():
        wb = _crear(ruta)
        return wb, wb[HOJA], dict(COL)
    wb = load_workbook(ruta)
    ws = _hoja(wb, ruta)
    mapa = mapa_columnas(ws)
    _asegurar_formato_sin_fecha(ws, mapa)
    return wb, ws, mapa


def ids_existentes(ruta: Path) -> set[str]:
    ruta = Path(ruta)
    if not ruta.exists():
        return set()
    ws = _hoja(load_workbook(ruta), ruta)
    i = mapa_columnas(ws)["ID"] - 1
    return {str(r[i]) for r in ws.iter_rows(min_row=2, values_only=True) if len(r) > i and r[i]}


def agregar(ruta: Path, archivo: str, id_doc: str, doc: DocumentoExtraido, vencimientos: list[Vencimiento]) -> int:
    ruta = Path(ruta)
    wb, ws, mapa = _abrir(ruta)
    fila = ws.max_row + 1

    for i, v in enumerate(vencimientos):
        valores = {
            "Vencimiento": v.vencimiento,
            "Estatus": "Pendiente",
            "Revisar": "Sí" if v.revisar else "No",
            "Actuación": v.actuacion,
            "Expediente": doc.numero_expediente,
            "Oficio": doc.numero_oficio,
            "Contribuyente": doc.contribuyente,
            "Autoridad": doc.autoridad_emisora,
            "Tipo de documento": doc.tipo_documento,
            "Medio de notificación": doc.medio_notificacion.replace("_", " "),
            "Fecha de notificación": v.fecha_notificacion,
            "Surte efectos": v.surte_efectos,
            "Días hábiles": v.dias or None,
            "Calendario": v.calendario,
            "Fundamento": v.fundamento,
            "Motivos de revisión": "\n".join(v.motivos),
            "Resumen": doc.resumen,
            "Confianza": doc.confianza,
            "Archivo": archivo,
            "ID": f"{id_doc}-{i + 1}",
            "Procesado": datetime.now().replace(microsecond=0),
        }
        for nombre, valor in valores.items():
            c = _escribir(ws, fila, mapa[nombre], valor)
            if isinstance(valor, datetime):
                c.number_format = "dd/mm/yyyy hh:mm"
            elif isinstance(valor, date):
                c.number_format = "dd/mm/yyyy"
            if nombre in ("Motivos de revisión", "Resumen", "Actuación"):
                c.alignment = Alignment(wrap_text=True, vertical="top")
        vc = get_column_letter(mapa["Vencimiento"])
        ws.cell(row=fila, column=mapa["Días naturales restantes"],
                value=f'=IF({vc}{fila}="","",{vc}{fila}-TODAY())')
        if v.revisar:
            ws.cell(row=fila, column=mapa["Revisar"]).font = Font(bold=True, color="C00000")
        fila += 1

    wb.save(ruta)
    return len(vencimientos)


def agregar_error(ruta: Path, archivo: str, id_doc: str, mensaje: str) -> bool:
    """Registra un documento que no se pudo procesar. Devuelve False si ya estaba registrado."""
    ruta = Path(ruta)
    id_error = f"{id_doc}-{SUFIJO_ERROR}"
    if id_error in ids_existentes(ruta):
        return False
    wb, ws, mapa = _abrir(ruta)
    fila = ws.max_row + 1
    valores = {
        "Estatus": "Pendiente",
        "Revisar": "Sí",
        "Actuación": "ERROR: no se pudo leer el documento. Revisar manualmente y calcular el plazo.",
        "Motivos de revisión": mensaje,
        "Archivo": archivo,
        "ID": id_error,
        "Procesado": datetime.now().replace(microsecond=0),
    }
    for nombre, valor in valores.items():
        c = _escribir(ws, fila, mapa[nombre], valor)
        if isinstance(valor, datetime):
            c.number_format = "dd/mm/yyyy hh:mm"
        if nombre in ("Motivos de revisión", "Actuación"):
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.cell(row=fila, column=mapa["Revisar"]).font = Font(bold=True, color="C00000")
    ws.cell(row=fila, column=mapa["Actuación"]).font = Font(bold=True, color="C00000")
    wb.save(ruta)
    return True


def cerrar_error(ruta: Path, id_doc: str) -> bool:
    """Si el documento tenía un renglón de error pendiente, lo marca como resuelto."""
    ruta = Path(ruta)
    if not ruta.exists():
        return False
    wb = load_workbook(ruta)
    ws = _hoja(wb, ruta)
    mapa = mapa_columnas(ws)
    id_error = f"{id_doc}-{SUFIJO_ERROR}"
    for fila in range(2, ws.max_row + 1):
        if ws.cell(row=fila, column=mapa["ID"]).value == id_error:
            estatus = ws.cell(row=fila, column=mapa["Estatus"])
            if estatus.value != "Pendiente":
                return False
            estatus.value = "No aplica"
            anterior = ws.cell(row=fila, column=mapa["Motivos de revisión"]).value or ""
            _escribir(ws, fila, mapa["Motivos de revisión"],
                      f"{anterior}\nResuelto: se procesó correctamente el {datetime.now():%d/%m/%Y %H:%M}.".strip())
            wb.save(ruta)
            return True
    return False
