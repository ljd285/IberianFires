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
