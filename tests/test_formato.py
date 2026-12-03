"""Cambio 3: renglones pendientes sin fecha de vencimiento en naranja."""
from datetime import date

from openpyxl import load_workbook
from openpyxl.formatting.formatting import ConditionalFormattingList

from plazos.computo import Vencimiento
from plazos.excel import HOJA, _crear, _formula_sin_fecha, agregar, agregar_error
from plazos.modelos import DocumentoExtraido

DOC = DocumentoExtraido(tipo_documento="x", autoridad_emisora="x", calendario_emisor="SAT",
                        medio_notificacion="desconocido", resumen="x", confianza="media")
SIN_FECHA = Vencimiento(actuacion="Desvirtuar observaciones", fundamento="", dias=20, calendario="SAT",
                        fecha_notificacion=None, surte_efectos=None, vencimiento=None, revisar=True)


def _reglas_naranja(ruta):
    ws = load_workbook(ruta)[HOJA]
    f = _formula_sin_fecha()
    return [r for cf in ws.conditional_formatting for r in cf.rules if f in (r.formula or [])]


def test_formula_usa_columnas_correctas():
    # A = Vencimiento, C = Estatus, F = Actuación (para no pintar renglones vacíos)
    assert _formula_sin_fecha() == 'AND($A2="",$F2<>"",$C2<>"Presentado",$C2<>"No aplica")'


def test_excel_nuevo_tiene_naranja_una_sola_vez(tmp_path):
    xl = tmp_path / "v.xlsx"
    agregar(xl, "a.pdf", "id1", DOC, [SIN_FECHA])
    agregar(xl, "b.pdf", "id2", DOC, [SIN_FECHA])
    agregar_error(xl, "c.pdf", "id3", "fallo")
    (regla,) = _reglas_naranja(xl)
    assert regla.dxf.fill.fgColor.rgb.endswith("FFD8A8")


def test_excel_anterior_recibe_naranja(tmp_path):
    """Un Excel creado antes del cambio (sin la regla) la recibe al agregar renglones."""
    xl = tmp_path / "v.xlsx"
    wb = _crear(xl)
    wb[HOJA].conditional_formatting = ConditionalFormattingList()  # simula el formato viejo
    wb.save(xl)
    assert _reglas_naranja(xl) == []
    agregar(xl, "a.pdf", "id1", DOC, [SIN_FECHA])
    assert len(_reglas_naranja(xl)) == 1
