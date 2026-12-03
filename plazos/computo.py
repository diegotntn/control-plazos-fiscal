"""Cómputo determinista de vencimientos. El modelo de IA nunca calcula fechas."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from .calendario import Calendario
from .modelos import DocumentoExtraido


@dataclass
class Regla:
    clave: str
    descripcion: str
    dias: int
    calendario: str
    fundamento: str
    verificado: bool


def cargar_reglas(ruta: Path) -> dict[str, Regla]:
    datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))
    return {
        clave: Regla(
            clave=clave,
            descripcion=r["descripcion"],
            dias=int(r["dias"]),
            calendario=r["calendario"],
            fundamento=r.get("fundamento", ""),
            verificado=bool(r.get("verificado", False)),
        )
        for clave, r in datos["reglas"].items()
    }


@dataclass
class Vencimiento:
    actuacion: str
    fundamento: str
    dias: int
    calendario: str
    fecha_notificacion: date | None
    surte_efectos: date | None
    vencimiento: date | None
    revisar: bool = False
    motivos: list[str] = field(default_factory=list)


def notificacion_efectiva(doc: DocumentoExtraido, cal: Calendario) -> tuple[date | None, list[str]]:
    """Fecha en que se tiene por hecha la notificación.

    Buzón tributario (art. 134 fr. I CFF): se tiene por hecha en la fecha de apertura;
    si no se abre en 3 días hábiles, al cuarto día hábil siguiente al envío del aviso.
    Si no se conoce la apertura, se usa la fecha del aviso (supuesto más conservador).
    """
    motivos: list[str] = []
    if doc.medio_notificacion == "buzon_tributario":
        aviso = doc.fecha_aviso_buzon
        if doc.fecha_apertura_buzon:
            if aviso:
                cuarto_dia = cal.sumar_habiles(aviso, 4)
                return min(doc.fecha_apertura_buzon, cuarto_dia), motivos
            return doc.fecha_apertura_buzon, motivos
        if aviso:
            tardia = cal.sumar_habiles(aviso, 4)
            motivos.append(
                f"Buzón sin fecha de apertura: se calculó con la fecha del aviso ({aviso:%d/%m/%Y}). "
                f"Si no se abrió, la notificación se tiene por hecha el {tardia:%d/%m/%Y}."
            )
            return aviso, motivos
        if doc.fecha_notificacion:
            return doc.fecha_notificacion, motivos
        return None, ["Buzón tributario sin fecha de aviso ni de apertura."]
    if doc.fecha_notificacion:
        return doc.fecha_notificacion, motivos
    return None, ["No se encontró la fecha de notificación en el documento."]


PLAZO_MIN, PLAZO_MAX = 1, 120          # rango razonable para un plazo expreso, en días hábiles
ANTIGUEDAD_MAX = 365                    # días naturales; una notificación más vieja es sospechosa
_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _f(d: date) -> str:
    return f"{d:%d/%m/%Y}"


def revisar_fechas(doc: DocumentoExtraido, notif: date | None, cal: Calendario, hoy: date) -> list[str]:
    """Señala fechas incoherentes. No cambia el cómputo; solo agrega motivos de revisión."""
    motivos: list[str] = []
    if notif:
        if doc.fecha_emision and notif < doc.fecha_emision:
            motivos.append(f"La fecha de notificación ({_f(notif)}) es anterior a la de emisión "
                           f"({_f(doc.fecha_emision)}); revisar si se leyó bien.")
        if notif > hoy:
            motivos.append(f"La fecha de notificación ({_f(notif)}) es posterior a hoy; revisar si se leyó bien (p. ej. el año).")
        elif (hoy - notif).days > ANTIGUEDAD_MAX:
            motivos.append(f"La notificación ({_f(notif)}) tiene más de un año; revisar si se leyó bien o si el plazo ya venció.")
        if not cal.es_habil(notif):
            motivos.append(f"La notificación cayó en día inhábil ({_DIAS[notif.weekday()]} {_f(notif)}). Se computó como si "
                           "surtiera efectos el siguiente día hábil, lo que puede adelantar el vencimiento un día; confirmar.")
    if (doc.medio_notificacion == "buzon_tributario" and doc.fecha_aviso_buzon and doc.fecha_apertura_buzon
            and doc.fecha_apertura_buzon < doc.fecha_aviso_buzon):
        motivos.append(f"En el buzón, la fecha de apertura ({_f(doc.fecha_apertura_buzon)}) es anterior a la del aviso "
                       f"({_f(doc.fecha_aviso_buzon)}); revisar.")
    return motivos


def _normalizar_clave(clave: str) -> str:
    return clave.strip().lower().replace(" ", "_")


def calcular(
    doc: DocumentoExtraido,
    reglas: dict[str, Regla],
    calendarios: dict[str, Calendario],
    hoy: date | None = None,
) -> list[Vencimiento]:
    hoy = hoy or date.today()
    resultados: list[Vencimiento] = []

    cal_emisor = calendarios.get(doc.calendario_emisor)
    motivos_base: list[str] = []
    if cal_emisor is None:
        cal_emisor = calendarios["SAT"]
        motivos_base.append(f"Autoridad emisora sin calendario propio ({doc.autoridad_emisora}); se usó el del SAT para el surtimiento de efectos.")

    notif, m = notificacion_efectiva(doc, cal_emisor)
    motivos_base += m
    efectos = cal_emisor.siguiente_habil(notif) if notif else None  # art. 135 CFF / art. 70 LFPCA
    motivos_base += revisar_fechas(doc, notif, cal_emisor, hoy)

    if doc.confianza != "alta":
        motivos_base.append(f"Confianza de la extracción: {doc.confianza}.")
    if doc.observaciones:
        motivos_base.append(doc.observaciones)

    pendientes: list[tuple[str, str, int, str, bool]] = []
    vistas: set[str] = set()
    for clave_original in doc.plazos_aplicables:
        clave = _normalizar_clave(clave_original)
        if clave in vistas:
            continue  # el modelo repitió la regla: un solo renglón
        vistas.add(clave)
        r = reglas.get(clave)
        if r is None:
            resultados.append(Vencimiento(
                actuacion=f"Regla desconocida: {clave_original}", fundamento="", dias=0,
                calendario="", fecha_notificacion=notif, surte_efectos=efectos,
                vencimiento=None, revisar=True, motivos=motivos_base + ["Regla no definida en reglas.yaml."],
            ))
            continue
        pendientes.append((r.descripcion, r.fundamento, r.dias, r.calendario, r.verificado))

    plazo_expreso = doc.plazo_expreso_dias
    if plazo_expreso is not None and not (PLAZO_MIN <= plazo_expreso <= PLAZO_MAX):
        motivos_base.append(f"El documento indica un plazo de {plazo_expreso} días, fuera de lo razonable "
                            f"({PLAZO_MIN} a {PLAZO_MAX} días hábiles); no se usó para calcular. Revisar el documento.")
        plazo_expreso = None

    if plazo_expreso:
        texto = doc.plazo_expreso_texto or "Plazo otorgado expresamente en el documento"
        dias_reglas = sorted({p[2] for p in pendientes})
        if plazo_expreso in dias_reglas:
            pass  # el documento repite el plazo legal: no se agrega un renglón duplicado
        else:
            if dias_reglas:
                motivos_base.append(
                    f"Discrepancia: el documento otorga {plazo_expreso} días hábiles y la regla legal "
                    f"{' / '.join(str(d) for d in dias_reglas)}; confirmar cuál aplica."
                )
            pendientes.append((texto, "Plazo expreso en el documento", plazo_expreso, cal_emisor.clave, True))

    if not pendientes:
        if resultados:
            return resultados
        resultados.append(Vencimiento(
            actuacion="Sin plazo identificado", fundamento="", dias=0, calendario="",
            fecha_notificacion=notif, surte_efectos=efectos, vencimiento=None, revisar=True,
            motivos=motivos_base + ([] if doc.plazo_expreso_dias is not None
                                    else ["Claude no identificó ningún plazo; revisar el documento."]),
        ))
        return resultados

    for descripcion, fundamento, dias, clave_cal, verificado in pendientes:
        cal = calendarios[clave_cal]
        motivos = list(motivos_base)
        venc = cal.sumar_habiles(efectos, dias) if efectos else None
        if not verificado:
            motivos.append("Regla de plazo pendiente de validar por el despacho.")
        if venc and cal.fuera_de_cobertura(venc):
            motivos.append(
                f"El cómputo pasa del {cal.confirmado_hasta:%d/%m/%Y}, último día con calendario {cal.clave} confirmado; "
                "puede haber días inhábiles adicionales (el vencimiento real sería igual o posterior)."
            )
        resultados.append(Vencimiento(
            actuacion=descripcion, fundamento=fundamento, dias=dias, calendario=clave_cal,
            fecha_notificacion=notif, surte_efectos=efectos, vencimiento=venc,
            revisar=bool(motivos) or venc is None, motivos=motivos,
        ))
    return resultados
