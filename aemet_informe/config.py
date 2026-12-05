"""Constantes compartidas entre era5_evento.py y mapas_sinopticos.py."""
from pathlib import Path

# Punto de interés: la Vall d'Uixó (Castellón)
PUNTO_NOMBRE = "Vall d'Uixó"
PUNTO_LAT = 39.82
PUNTO_LON = -0.23

# Longitud de referencia sobre el Atlántico, a la misma latitud que el punto
LON_ATLANTICO = -9.0

# Dominio sinóptico por defecto: (norte, oeste, sur, este)
AREA_SINOPTICA = (55.0, -30.0, 25.0, 10.0)

# Niveles de presión (hPa) y pasadas por defecto
NIVELES = (500, 850)
HORAS = (0, 6, 12, 18)

# Corte vertical tipo Föhn: banda estrecha alrededor de la latitud del punto
NIVELES_FOEHN = (1000, 975, 950, 925, 900, 850, 800, 750, 700, 600, 500)
AREA_FOEHN = (PUNTO_LAT + 1.0, -12.0, PUNTO_LAT - 1.0, 3.0)  # N, W, S, E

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


def parse_horas(texto: str | None) -> tuple[int, ...]:
    """'12' -> (12,);  '0,6,12,18' -> (0, 6, 12, 18)."""
    if not texto:
        return HORAS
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
        "effis_otros": "Other fires that day",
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
        "effis_otros": "Otros incendios ese día",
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
