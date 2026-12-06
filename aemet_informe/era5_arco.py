"""ERA5 desde ARCO-ERA5 (copia pública de Google), sin cola del CDS.

Escribe en eventos/<fecha>/ los mismos NetCDF que era5_evento.py (vía CDS), de modo que
mapas_sinopticos.py y corte_foehn.py funcionan igual con cualquiera de las dos fuentes.

    gs://gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3
    ERA5 horario, 0,25°, 37 niveles, 1940 -> ~5 meses atrás (ERA5T al final).

Es la misma reanálisis ERA5 (Copernicus/ECMWF); al citarla, indicar que se descargó de ARCO-ERA5.
Cada trozo del almacén es un globo completo de una hora, así que se descarga bastante más
de lo que se guarda (decenas de MB por variable y hora): en un runner de Actions son minutos.
"""
from __future__ import annotations

import sys
from pathlib import Path

import xarray as xr

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aemet_informe import config  # noqa: E402

ZARR = "gs://gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3"

# nombre en ARCO -> nombre corto que esperan los lectores (mapas_sinopticos / corte_foehn)
VARS_NIVELES = {"geopotential": "z", "temperature": "t",
                "u_component_of_wind": "u", "v_component_of_wind": "v"}
VARS_NIVELES_FOEHN = {**VARS_NIVELES, "specific_humidity": "q"}
VARS_SUPERFICIE = {"mean_sea_level_pressure": "msl"}
VARS_SUPERFICIE_FOEHN = {
    "10m_u_component_of_wind": "u10", "10m_v_component_of_wind": "v10",
    "2m_temperature": "t2m", "2m_dewpoint_temperature": "d2m",
    "surface_pressure": "sp",
    "geopotential_at_surface": "z",  # orografía; el lector la renombra a 'zs'
}


def abrir() -> xr.Dataset:
    return xr.open_zarr(ZARR, chunks=None, storage_options={"token": "anon"})


def _tiempos(dias, horas) -> list[str]:
    return [f"{d.isoformat()}T{h:02d}:00" for d in dias for h in horas]


def _extraer(ds: xr.Dataset, variables: dict, tiempos, area, niveles=None) -> xr.Dataset:
    """Recorta tiempos/área/niveles. area = (N, W, S, E) con W/E en -180..180."""
    n, w, s, e = area
    sub = ds[list(variables)].sel(time=tiempos)
    if niveles is not None:
        sub = sub.sel(level=list(niveles))
    # ARCO: lat de 90 a -90 y lon 0..360 -> lon -180..180 ascendente
    sub = sub.assign_coords(longitude=(((sub["longitude"] + 180) % 360) - 180)).sortby("longitude")
    sub = sub.sel(latitude=slice(n, s), longitude=slice(w, e))
    return sub.rename(variables).load()


def _guardar(ds: xr.Dataset, destino: Path) -> None:
    parcial = destino.with_name(destino.name + ".part")
    ds.to_netcdf(parcial)
    parcial.replace(destino)


def escribir_evento(ds: xr.Dataset, dias, horas, area, carpeta: Path, forzar: bool,
                    sinoptico: bool, foehn: bool) -> None:
    """Escribe los NetCDF del evento a partir de un Dataset estilo ARCO-ERA5."""
    carpeta.mkdir(parents=True, exist_ok=True)
    tiempos = _tiempos(dias, horas)
    trabajos = []
    if foehn:
        a = config.AREA_FOEHN
        trabajos += [
            (config.NC_FOEHN_NIVELES, VARS_NIVELES_FOEHN, a, config.NIVELES_FOEHN),
            (config.NC_FOEHN_SUPERFICIE, VARS_SUPERFICIE_FOEHN, a, None),
        ]
    if sinoptico:
        trabajos += [
            (config.NC_NIVELES, VARS_NIVELES, area, config.NIVELES),
            (config.NC_SUPERFICIE, VARS_SUPERFICIE, area, None),
        ]
    for nombre, variables, a, niveles in trabajos:
        destino = carpeta / nombre
        if destino.exists() and not forzar:
            print(f"[arco] ya existe {destino} (usa --forzar para rehacer)")
            continue
        print(f"[arco] leyendo {sorted(variables.values())} -> {destino}", flush=True)
        _guardar(_extraer(ds, variables, tiempos, a, niveles), destino)
        print(f"[arco] ok {destino}", flush=True)
    print(f"[arco] listo: {carpeta}")


def descargar(dias, carpeta: Path, horas, area, forzar: bool, sinoptico: bool, foehn: bool) -> None:
    escribir_evento(abrir(), dias, horas, area, carpeta, forzar, sinoptico, foehn)
