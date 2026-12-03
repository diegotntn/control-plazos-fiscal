"""Tabla de vencimientos en Excel."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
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
COL = {nombre: i + 1 for i, (nombre, _) in enumerate(COLUMNAS)}

ROJO = PatternFill("solid", fgColor="F8D7DA")
AMARILLO = PatternFill("solid", fgColor="FFF3CD")
GRIS = PatternFill("solid", fgColor="E2E3E5")
NARANJA = PatternFill("solid", fgColor="FFD8A8")
ENCABEZADO = PatternFill("solid", fgColor="1F3864")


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
    _asegurar_formato_sin_fecha(ws)
    wb.save(ruta)
    return wb


def _formula_sin_fecha() -> str:
    v = get_column_letter(COL["Vencimiento"])
    est = get_column_letter(COL["Estatus"])
    act = get_column_letter(COL["Actuación"])
    return f'AND(${v}2="",${act}2<>"",${est}2<>"Presentado",${est}2<>"No aplica")'


def _asegurar_formato_sin_fecha(ws) -> None:
    """Pinta de naranja los renglones pendientes sin fecha de vencimiento.
    También se agrega a Excel creados antes de este cambio."""
    formula = _formula_sin_fecha()
    for cf in ws.conditional_formatting:
        for regla in cf.rules:
            if formula in (regla.formula or []):
                return
    rango = f"A2:{get_column_letter(len(COLUMNAS))}5000"
    ws.conditional_formatting.add(rango, FormulaRule(formula=[formula], fill=NARANJA, stopIfTrue=True))


def _abrir(ruta: Path) -> Workbook:
    if not ruta.exists():
        return _crear(ruta)
    wb = load_workbook(ruta)
    _asegurar_formato_sin_fecha(wb[HOJA])
    return wb


SUFIJO_ERROR = "ERR"


def ids_existentes(ruta: Path) -> set[str]:
    if not Path(ruta).exists():
        return set()
    ws = load_workbook(ruta)[HOJA]
    return {str(r[COL["ID"] - 1]) for r in ws.iter_rows(min_row=2, values_only=True) if r[COL["ID"] - 1]}


def agregar(ruta: Path, archivo: str, id_doc: str, doc: DocumentoExtraido, vencimientos: list[Vencimiento]) -> int:
    ruta = Path(ruta)
    wb = _abrir(ruta)
    ws = wb[HOJA]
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
            c = ws.cell(row=fila, column=COL[nombre], value=valor)
            if isinstance(valor, datetime):
                c.number_format = "dd/mm/yyyy hh:mm"
            elif isinstance(valor, date):
                c.number_format = "dd/mm/yyyy"
            if nombre in ("Motivos de revisión", "Resumen", "Actuación"):
                c.alignment = Alignment(wrap_text=True, vertical="top")
        vc = get_column_letter(COL["Vencimiento"])
        ws.cell(row=fila, column=COL["Días naturales restantes"],
                value=f'=IF({vc}{fila}="","",{vc}{fila}-TODAY())')
        if v.revisar:
            ws.cell(row=fila, column=COL["Revisar"]).font = Font(bold=True, color="C00000")
        fila += 1

    wb.save(ruta)
    return len(vencimientos)


def agregar_error(ruta: Path, archivo: str, id_doc: str, mensaje: str) -> bool:
    """Registra un documento que no se pudo procesar. Devuelve False si ya estaba registrado."""
    ruta = Path(ruta)
    id_error = f"{id_doc}-{SUFIJO_ERROR}"
    if id_error in ids_existentes(ruta):
        return False
    wb = _abrir(ruta)
    ws = wb[HOJA]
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
        c = ws.cell(row=fila, column=COL[nombre], value=valor)
        if isinstance(valor, datetime):
            c.number_format = "dd/mm/yyyy hh:mm"
        if nombre in ("Motivos de revisión", "Actuación"):
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.cell(row=fila, column=COL["Revisar"]).font = Font(bold=True, color="C00000")
    ws.cell(row=fila, column=COL["Actuación"]).font = Font(bold=True, color="C00000")
    wb.save(ruta)
    return True


def cerrar_error(ruta: Path, id_doc: str) -> bool:
    """Si el documento tenía un renglón de error pendiente, lo marca como resuelto."""
    ruta = Path(ruta)
    if not ruta.exists():
        return False
    wb = load_workbook(ruta)
    ws = wb[HOJA]
    id_error = f"{id_doc}-{SUFIJO_ERROR}"
    for fila in range(2, ws.max_row + 1):
        if ws.cell(row=fila, column=COL["ID"]).value == id_error:
            estatus = ws.cell(row=fila, column=COL["Estatus"])
            if estatus.value != "Pendiente":
                return False
            estatus.value = "No aplica"
            motivos = ws.cell(row=fila, column=COL["Motivos de revisión"])
            motivos.value = f"{motivos.value or ''}\nResuelto: se procesó correctamente el {datetime.now():%d/%m/%Y %H:%M}.".strip()
            wb.save(ruta)
            return True
    return False
