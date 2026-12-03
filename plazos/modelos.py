"""Esquema de lo que Claude extrae de cada documento."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field

MedioNotificacion = Literal[
    "personal",
    "buzon_tributario",
    "boletin_jurisdiccional",
    "juicio_en_linea",
    "correo_certificado",
    "estrados",
    "otro",
    "desconocido",
]


class DocumentoExtraido(BaseModel):
    tipo_documento: str = Field(description="Qué es el documento, p. ej. 'Resolución determinante de crédito fiscal', 'Acuerdo que admite la contestación de demanda'.")
    autoridad_emisora: str = Field(description="Autoridad u órgano que emite el documento, tal como aparece.")
    calendario_emisor: Literal["SAT", "TFJA", "PJF", "OTRA"] = Field(description="SAT para cualquier autoridad fiscal federal; TFJA para Salas del Tribunal Federal de Justicia Administrativa; PJF para juzgados y tribunales federales.")
    numero_expediente: Optional[str] = Field(None, description="Número de expediente o juicio, si aparece.")
    numero_oficio: Optional[str] = Field(None, description="Número de oficio o resolución, si aparece.")
    contribuyente: Optional[str] = Field(None, description="Nombre o razón social del contribuyente / actor representado.")
    rfc: Optional[str] = None
    fecha_emision: Optional[date] = Field(None, description="Fecha en que se emitió el documento.")
    medio_notificacion: MedioNotificacion = Field(description="Medio por el que se notificó.")
    fecha_notificacion: Optional[date] = Field(None, description="Fecha en que se practicó la notificación (acta, constancia o acuse). NO es la fecha de emisión. Null si el documento no la muestra.")
    fecha_aviso_buzon: Optional[date] = Field(None, description="Solo buzón tributario: fecha de envío del aviso electrónico.")
    fecha_apertura_buzon: Optional[date] = Field(None, description="Solo buzón tributario: fecha de apertura del documento según el acuse de recibo.")
    cita_fecha_notificacion: Optional[str] = Field(None, description="Fragmento textual del documento del que sale la fecha de notificación.")
    plazos_aplicables: list[str] = Field(default_factory=list, description="Claves de las reglas de plazo que este documento dispara (de la lista proporcionada). Lista vacía si ninguna aplica.")
    plazo_expreso_dias: Optional[int] = Field(None, description="Si el documento otorga expresamente un plazo en días (p. ej. 'se le otorga un plazo de 10 días'), el número de días.")
    plazo_expreso_texto: Optional[str] = Field(None, description="Fragmento textual donde se otorga el plazo expreso y qué debe hacerse.")
    resumen: str = Field(description="Resumen de 1-3 oraciones: qué resuelve u ordena el documento y qué debe hacer el despacho.")
    confianza: Literal["alta", "media", "baja"] = Field(description="Qué tan seguro estás de las fechas y del tipo de plazo.")
    observaciones: Optional[str] = Field(None, description="Cualquier duda o ambigüedad que el abogado deba revisar.")
