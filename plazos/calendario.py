"""Calendarios de días hábiles por autoridad."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import yaml


def _n_lunes(anio: int, mes: int, n: int) -> date:
    """n-ésimo lunes del mes."""
    d = date(anio, mes, 1)
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d + timedelta(weeks=n - 1)


def festivos_cff(anio: int) -> set[date]:
    """Días inhábiles del art. 12 CFF para un año."""
    dias = {
        date(anio, 1, 1),
        _n_lunes(anio, 2, 1),   # conmemoración del 5 de febrero
        _n_lunes(anio, 3, 3),   # conmemoración del 21 de marzo
        date(anio, 5, 1),
        date(anio, 5, 5),
        date(anio, 9, 16),
        _n_lunes(anio, 11, 3),  # conmemoración del 20 de noviembre
        date(anio, 12, 25),
    }
    if (anio - 2024) % 6 == 0:  # transmisión del Poder Ejecutivo Federal
        dias.add(date(anio, 12, 1))
    return dias


@dataclass
class Calendario:
    clave: str
    nombre: str
    incluye_festivos_cff: bool
    dias_inhabiles: set[date] = field(default_factory=set)
    confirmado_hasta: date | None = None
    nota: str = ""

    def es_habil(self, d: date) -> bool:
        if d.weekday() >= 5:
            return False
        if d in self.dias_inhabiles:
            return False
        if self.incluye_festivos_cff and d in festivos_cff(d.year):
            return False
        return True

    def siguiente_habil(self, d: date) -> date:
        """Primer día hábil estrictamente posterior a `d`."""
        d += timedelta(days=1)
        while not self.es_habil(d):
            d += timedelta(days=1)
        return d

    def sumar_habiles(self, d: date, n: int) -> date:
        """El n-ésimo día hábil posterior a `d` (sin contar `d`)."""
        for _ in range(n):
            d = self.siguiente_habil(d)
        return d

    def fuera_de_cobertura(self, hasta: date) -> bool:
        return self.confirmado_hasta is None or hasta > self.confirmado_hasta


def _a_fecha(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def cargar_calendarios(ruta: Path) -> dict[str, Calendario]:
    datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))
    cals: dict[str, Calendario] = {}
    for clave, c in datos["calendarios"].items():
        dias = {_a_fecha(d) for d in c.get("dias_inhabiles") or []}
        for p in c.get("periodos_inhabiles") or []:
            d, fin = _a_fecha(p["desde"]), _a_fecha(p["hasta"])
            while d <= fin:
                dias.add(d)
                d += timedelta(days=1)
        cals[clave] = Calendario(
            clave=clave,
            nombre=c.get("nombre", clave),
            incluye_festivos_cff=bool(c.get("incluye_festivos_cff", True)),
            dias_inhabiles=dias,
            confirmado_hasta=_a_fecha(c["confirmado_hasta"]) if c.get("confirmado_hasta") else None,
            nota=(c.get("nota") or "").strip(),
        )
    return cals
