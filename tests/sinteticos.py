"""Genera NetCDF falsos con la estructura del CDS (solo para probar el pipeline)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import xarray as xr

from aemet_informe import config


def _coords(area, paso=0.25, niveles=None, horas=(0, 12), fecha="2026-07-25"):
    n, w, s, e = area
    lat = np.arange(n, s - 1e-9, -paso)
    lon = np.arange(w, e + 1e-9, paso)
    t = pd.to_datetime([f"{fecha} {h:02d}:00" for h in horas])
    c = {"valid_time": t, "latitude": lat, "longitude": lon}
    if niveles:
        c = {"valid_time": t, "pressure_level": list(niveles), **c}
    return c


def _campo(c, f):
    dims = list(c)
    grids = np.meshgrid(*[np.arange(len(v)) for v in c.values()], indexing="ij")
    return (dims, f(*grids))


def sinoptico(carpeta, **kw):
    c = _coords(config.AREA_SINOPTICA, paso=1.0, niveles=config.NIVELES, **kw)
    niv = xr.Dataset({
        "z": _campo(c, lambda *g: 5500 * 9.8 + 300 * np.sin(g[3] / 8) + 50 * g[0]),
        "t": _campo(c, lambda *g: 270 + 10 * (g[1] == 1) + 0.1 * g[2]),
        "u": _campo(c, lambda *g: 15 + 5 * np.sin(g[3] / 6)),
        "v": _campo(c, lambda *g: 3 * np.cos(g[2] / 5)),
    }, coords=c)
    c1 = {**c, "pressure_level": [1000]}
    z1000 = xr.Dataset(
        {"z": _campo(c1, lambda *g: 9.80665 * (200 - 150 * np.cos(g[2] / 6) + 5 * g[0]))}, coords=c1)
    niv.to_netcdf(carpeta / config.NC_NIVELES)
    z1000.to_netcdf(carpeta / config.NC_Z1000)


def foehn(carpeta, **kw):
    c = _coords(config.AREA_FOEHN, niveles=config.NIVELES_FOEHN, **kw)
    lon = c["longitude"]
    # cordillera sintética: cresta de ~1200 m en lon -1.5 (sistema Ibérico)
    oro = 1200 * np.exp(-((lon + 1.5) / 1.2) ** 2) + 100
    p = np.array(config.NIVELES_FOEHN, dtype=float)
    c2 = {k: v for k, v in c.items() if k != "pressure_level"}
    g = lambda *a: a  # noqa: E731
    niv = xr.Dataset({
        "z": _campo(c, lambda *g: 9.8 * 44330 * (1 - (p[g[1]] / 1013.25) ** 0.1903)),
        "t": _campo(c, lambda *g: 288 * (p[g[1]] / 1000) ** 0.19 + 6 * (g[3] > 20)),
        "u": _campo(c, lambda *g: 10 + 15 * np.exp(-((g[3] - 50) / 15) ** 2) * (p[g[1]] < 900)),
        "v": _campo(c, lambda *g: 1.0 + 0 * g[0]),
        "q": _campo(c, lambda *g: 0.012 * (p[g[1]] / 1000) ** 2 * (1 - 0.5 * (g[3] > 20))),
    }, coords=c)
    sp = 101300 * np.exp(-oro / 8000)
    sup = xr.Dataset({
        "u10": _campo(c2, lambda *g: 3 + 6 * (g[2] > 50)),
        "v10": _campo(c2, lambda *g: 0 * g[0] + 1.0),
        "t2m": _campo(c2, lambda *g: 295 + 10 * (g[2] > 50)),
        "d2m": _campo(c2, lambda *g: 288 - 14 * (g[2] > 50)),
        "sp": _campo(c2, lambda *g: sp[g[2]] + 0 * g[0]),
        "z": _campo(c2, lambda *g: oro[g[2]] * 9.80665 + 0 * g[0]),
    }, coords=c2)
    niv.to_netcdf(carpeta / config.NC_FOEHN_NIVELES)
    sup.to_netcdf(carpeta / config.NC_FOEHN_SUPERFICIE)


def arco(horas=(0, 12), fecha="2026-07-25", paso=1.0):
    """Dataset con la geometría de ARCO-ERA5: lat 90..-90, lon 0..360, nombres largos."""
    lat = np.arange(90, -90 - 1e-9, -paso)
    lon = np.arange(0, 360, paso)
    niv = [500, 700, 850, 925, 1000, 975, 950, 900, 800, 750, 600]
    niv = sorted(set(niv) | set(config.NIVELES_FOEHN) | set(config.NIVELES))
    t = pd.to_datetime([f"{fecha} {h:02d}:00" for h in horas])
    c3 = {"time": t, "level": niv, "latitude": lat, "longitude": lon}
    c2 = {"time": t, "latitude": lat, "longitude": lon}
    lon180 = ((lon + 180) % 360) - 180
    oro = 1200 * np.exp(-((lon180 + 1.5) / 1.2) ** 2) + 100
    p = np.array(niv, dtype=float)

    def v3(f):
        return _campo(c3, f)

    def v2(f):
        return _campo(c2, f)
    return xr.Dataset({
        "geopotential": v3(lambda *g: 9.8 * 44330 * (1 - (p[g[1]] / 1013.25) ** 0.1903) + 80 * np.sin(g[3] / 25) + 0 * g[0]),
        "temperature": v3(lambda *g: 288 * (p[g[1]] / 1000) ** 0.19 - 0.1 * g[2] + 0.02 * g[3]),
        "u_component_of_wind": v3(lambda *g: 10 + 5 * np.sin(g[3] / 30) + 0 * g[0]),
        "v_component_of_wind": v3(lambda *g: 2 + 0 * g[0]),
        "specific_humidity": v3(lambda *g: 0.008 * (p[g[1]] / 1000) ** 2 + 0 * g[0]),
        "mean_sea_level_pressure": v2(lambda *g: 101000 - 500 * np.cos(g[1] / 20) + 300 * np.sin(g[2] / 25) + 0 * g[0]),
        "10m_u_component_of_wind": v2(lambda *g: 4 + 0 * g[0]),
        "10m_v_component_of_wind": v2(lambda *g: 1 + 0 * g[0]),
        "2m_temperature": v2(lambda *g: 300 + 0 * g[0]),
        "2m_dewpoint_temperature": v2(lambda *g: 285 + 0 * g[0]),
        "surface_pressure": v2(lambda *g: 101300 * np.exp(-oro[g[2]] / 8000) + 0 * g[0]),
        "geopotential_at_surface": v2(lambda *g: oro[g[2]] * 9.80665 + 0 * g[0]),
    }, coords=c3)
