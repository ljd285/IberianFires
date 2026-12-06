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
NC_SUPERFICIE = f"{PREFIJO_NC}_superficie.nc"  # msl (fuente ARCO, o CDS si responde)
# Solo vía CDS: el dataset single-levels (msl) puede tener colas de horas; entonces se pide Z1000
# al dataset por niveles y se aproxima la PMSL (ver mapas_sinopticos.pmsl_aprox_pa).
NC_Z1000 = f"{PREFIJO_NC}_z1000.nc"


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


# --- Idioma de los textos de las figuras (por defecto inglés; --lang es en cada CLI) ---
IDIOMA = "en"
TEXTOS = {
    "en": {
        "lon": "Longitude (°)", "lat": "Latitude (°)",
        "t850": "T 850 hPa (°C)", "pmsl": "MSLP", "pmsl_aprox": "MSLP approx. from Z1000",
        "mapa1": "{pmsl} (hPa), T850 (°C) and wind at 850 hPa (kt)",
        "cb500": "Wind speed at 500 hPa (kt)", "mapa2": "Z500 (dam) and wind at 500 hPa (kt)",
        "presion": "Pressure (hPa)",
        "corte_t": "θ (K, contours) and wind speed (kt, colour)",
        "hr": "RH (%)", "hr_v10": "RH (%) · V10 (kt)",
        "corte_sup": "ERA5 · W–E section at {lat:.2f}°N · {ts:%Y-%m-%d %H:%M} UTC · magenta line: {punto}",
        "viento": "Wind (kt)", "dif": "MSLP Atlantic − point (hPa)",
        "serie_sup": "ERA5 · {punto} · evolution until {fecha}",
        "effis_t": "EFFIS · {commune} fire · start {inicio:%Y-%m-%d %H:%M} local · {area:,.0f} ha",
        "effis_otros": "Other fires that day", "effis_costa": "Coastline",
        "effis_punto": "{punto} (reference point)",
    },
    "es": {
        "lon": "Longitud (°)", "lat": "Latitud (°)",
        "t850": "T 850 hPa (°C)", "pmsl": "PMSL", "pmsl_aprox": "PMSL aprox. desde Z1000",
        "mapa1": "{pmsl} (hPa), T850 (°C) y viento 850 hPa (kt)",
        "cb500": "Velocidad del viento 500 hPa (kt)", "mapa2": "Z500 (dam) y viento 500 hPa (kt)",
        "presion": "Presión (hPa)",
        "corte_t": "θ (K, isolíneas) y velocidad del viento (kt, color)",
        "hr": "HR (%)", "hr_v10": "HR (%) · V10 (kt)",
        "corte_sup": "ERA5 · corte W–E a {lat:.2f}°N · {ts:%Y-%m-%d %H:%M} UTC · línea magenta: {punto}",
        "viento": "Viento (kt)", "dif": "PMSL Atlántico − punto (hPa)",
        "serie_sup": "ERA5 · {punto} · evolución hasta {fecha}",
        "effis_t": "EFFIS · incendio de {commune} · inicio {inicio:%Y-%m-%d %H:%M} local · {area:,.0f} ha",
        "effis_otros": "Otros incendios ese día", "effis_costa": "Línea de costa",
        "effis_punto": "{punto} (punto de referencia)",
    },
}


def set_idioma(lang: str) -> None:
    global IDIOMA
    if lang not in TEXTOS:
        raise ValueError(f"idioma no válido: {lang!r}")
    IDIOMA = lang


def t(clave: str, **kw) -> str:
    return TEXTOS[IDIOMA][clave].format(**kw) if kw else TEXTOS[IDIOMA][clave]
