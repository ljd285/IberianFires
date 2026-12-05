"""Constantes y carga de eventos.

Los datos de cada incendio viven en events/<id>.yaml; aquí se leen y se exponen
con los nombres de siempre (PUNTO_*, AREA_*...) para el evento por defecto.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
EVENTOS_YAML_DIR = RAIZ / "events"
EVENTO_DEFECTO = "vall_duixo_2026"


@dataclass(frozen=True)
class Evento:
    id: str
    nombre: str
    poniente_dia: str                      # AAAA-MM-DD
    punto_nombre: str
    punto_lat: float
    punto_lon: float
    area_sinoptica: tuple[float, float, float, float]   # N, W, S, E
    niveles: tuple[int, ...]
    horas: tuple[int, ...]
    area_foehn: tuple[float, float, float, float]       # N, W, S, E
    niveles_foehn: tuple[int, ...]
    lon_atlantico: float
    hectareas: float | None = None
    fechas: dict = field(default_factory=dict)
    estaciones: dict = field(default_factory=dict)
    bruto: dict = field(default_factory=dict, repr=False)


def _iso(v) -> str:
    return v.isoformat() if isinstance(v, date) else str(v)


def listar_eventos() -> list[str]:
    return sorted(p.stem for p in EVENTOS_YAML_DIR.glob("*.yaml"))


def cargar_evento(id_: str = EVENTO_DEFECTO) -> Evento:
    ruta = EVENTOS_YAML_DIR / f"{id_}.yaml"
    if not ruta.is_file():
        raise SystemExit(f"Evento {id_!r} no encontrado en {EVENTOS_YAML_DIR} "
                         f"(disponibles: {', '.join(listar_eventos()) or 'ninguno'})")
    d = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    try:
        punto, sin, fo = d["punto"], d["sinoptico"], d["foehn"]
        lat = float(punto["lat"])
        return Evento(
            id=d["id"], nombre=d["nombre"], poniente_dia=_iso(d["poniente_dia"]),
            punto_nombre=punto["nombre"], punto_lat=lat, punto_lon=float(punto["lon"]),
            area_sinoptica=tuple(float(x) for x in sin["area"]),
            niveles=tuple(int(x) for x in sin["niveles_hpa"]),
            horas=tuple(int(x) for x in sin["horas_utc"]),
            area_foehn=(lat + fo["semibanda_lat"], float(fo["oeste"]),
                        lat - fo["semibanda_lat"], float(fo["este"])),
            niveles_foehn=tuple(int(x) for x in fo["niveles_hpa"]),
            lon_atlantico=float(fo["lon_atlantico"]),
            hectareas=d.get("hectareas"),
            fechas={k: _iso(v) for k, v in (d.get("fechas") or {}).items()},
            estaciones=d.get("estaciones") or {}, bruto=d,
        )
    except KeyError as e:
        raise SystemExit(f"{ruta.name}: falta la clave {e}") from None


_EV = cargar_evento()

# Punto de interés del evento por defecto
PUNTO_NOMBRE = _EV.punto_nombre
PUNTO_LAT = _EV.punto_lat
PUNTO_LON = _EV.punto_lon

# Longitud de referencia sobre el Atlántico, a la misma latitud que el punto
LON_ATLANTICO = _EV.lon_atlantico

# Dominio sinóptico por defecto: (norte, oeste, sur, este)
AREA_SINOPTICA = _EV.area_sinoptica

# Niveles de presión (hPa) y pasadas por defecto
NIVELES = _EV.niveles
HORAS = _EV.horas

# Corte vertical tipo Föhn: banda estrecha alrededor de la latitud del punto
NIVELES_FOEHN = _EV.niveles_foehn
AREA_FOEHN = _EV.area_foehn  # N, W, S, E

# Carpeta raíz de eventos; cada evento vive en EVENTOS_DIR/<AAAA-MM-DD>
EVENTOS_DIR = Path("eventos")

# Nombres de los NetCDF que deja era5_evento.py --sinoptico
PREFIJO_NC = "era5_sinoptico"
NC_NIVELES = f"{PREFIJO_NC}_niveles.nc"      # z, t, u, v en 500 y 850 hPa
NC_SUPERFICIE = f"{PREFIJO_NC}_superficie.nc"  # msl


NC_FOEHN_NIVELES = "era5_foehn_niveles.nc"      # z, t, u, v, q en NIVELES_FOEHN
NC_FOEHN_SUPERFICIE = "era5_foehn_superficie.nc"  # u10, v10, t2m, d2m, sp, z (orografía)


def carpeta_evento(fecha: str, base: Path | str | None = None) -> Path:
    return Path(base) if base else EVENTOS_DIR / fecha


def parse_horas(texto: str | None, defecto: tuple[int, ...] = HORAS) -> tuple[int, ...]:
    """'12' -> (12,);  '0,6,12,18' -> (0, 6, 12, 18)."""
    if not texto:
        return defecto
    horas = tuple(sorted({int(h) for h in str(texto).replace(" ", "").split(",") if h != ""}))
    if not horas or any(h < 0 or h > 23 for h in horas):
        raise ValueError(f"--horas no válido: {texto!r}")
    return horas
