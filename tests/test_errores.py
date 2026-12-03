"""Cambio 2: los documentos que no se pueden leer quedan registrados en el Excel."""
import argparse
from datetime import date

from openpyxl import load_workbook

import plazos.extractor
import procesar
from plazos.excel import COL, HOJA, agregar_error, cerrar_error
from plazos.modelos import DocumentoExtraido


def _filas(ruta):
    ws = load_workbook(ruta)[HOJA]
    hdr = [c.value for c in ws[1]]
    return [dict(zip(hdr, r)) for r in ws.iter_rows(min_row=2, values_only=True)]


def test_error_se_registra_una_sola_vez(tmp_path):
    xl = tmp_path / "v.xlsx"
    assert agregar_error(xl, "a.pdf", "abc123", "fallo")
    assert not agregar_error(xl, "a.pdf", "abc123", "fallo otra vez")
    (f,) = _filas(xl)
    assert f["ID"] == "abc123-ERR"
    assert f["Revisar"] == "Sí" and f["Estatus"] == "Pendiente"
    assert f["Actuación"].startswith("ERROR")
    assert f["Vencimiento"] is None


def test_cerrar_error(tmp_path):
    xl = tmp_path / "v.xlsx"
    agregar_error(xl, "a.pdf", "abc123", "fallo")
    assert cerrar_error(xl, "abc123")
    (f,) = _filas(xl)
    assert f["Estatus"] == "No aplica"
    assert "Resuelto" in f["Motivos de revisión"]
    assert not cerrar_error(xl, "abc123")  # ya estaba cerrado
    assert not cerrar_error(xl, "otro")    # no existe


def _correr(tmp_path, monkeypatch, respuestas):
    """Corre procesar.cmd_procesar con un extractor falso que devuelve `respuestas` en orden."""
    class ExtractorFalso:
        def __init__(self, reglas):
            pass

        def extraer(self, pdf):
            r = respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

    monkeypatch.setattr(plazos.extractor, "Extractor", ExtractorFalso)
    args = argparse.Namespace(entrada=str(tmp_path / "entrada"), procesados=str(tmp_path / "procesados"),
                              excel=str(tmp_path / "v.xlsx"), sin_mover=False)
    return procesar.cmd_procesar(args)


def test_corrida_falla_reintenta_y_se_resuelve(tmp_path, monkeypatch):
    (tmp_path / "entrada").mkdir()
    (tmp_path / "entrada" / "oficio.pdf").write_bytes(b"%PDF-1.4 prueba")
    bueno = DocumentoExtraido(tipo_documento="Requerimiento", autoridad_emisora="SAT", calendario_emisor="SAT",
                              medio_notificacion="personal", fecha_notificacion=date(2026, 11, 25),
                              plazo_expreso_dias=15, resumen="x", confianza="alta")

    # 1a corrida: falla -> renglón de error, el PDF se queda en entrada/
    assert _correr(tmp_path, monkeypatch, [RuntimeError("sin conexión")]) == 1
    assert (tmp_path / "entrada" / "oficio.pdf").exists()
    filas = _filas(tmp_path / "v.xlsx")
    assert len(filas) == 1 and filas[0]["ID"].endswith("-ERR")
    assert "sin conexión" in filas[0]["Motivos de revisión"]

    # 2a corrida: vuelve a fallar -> no se duplica el renglón de error
    assert _correr(tmp_path, monkeypatch, [RuntimeError("sin conexión")]) == 1
    assert len(_filas(tmp_path / "v.xlsx")) == 1

    # 3a corrida: ahora sí se lee -> renglón de vencimiento y el error queda resuelto
    assert _correr(tmp_path, monkeypatch, [bueno]) == 0
    filas = _filas(tmp_path / "v.xlsx")
    assert len(filas) == 2
    error, venc = filas
    assert error["Estatus"] == "No aplica"
    assert venc["Vencimiento"].date() == date(2026, 12, 17)
    assert not (tmp_path / "entrada" / "oficio.pdf").exists()
    assert (tmp_path / "procesados" / "oficio.pdf").exists()

    # 4a corrida: el mismo PDF otra vez -> se reconoce como ya procesado
    (tmp_path / "entrada" / "oficio.pdf").write_bytes(b"%PDF-1.4 prueba")
    assert _correr(tmp_path, monkeypatch, []) == 0
    assert len(_filas(tmp_path / "v.xlsx")) == 2
