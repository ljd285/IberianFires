"""Mapas sinópticos y serie en el punto a partir de los NetCDF de era5_evento.py.

Uso:
    python -m aemet_informe.mapas_sinopticos --fecha 2026-07-25 [--horas 12]

Lee eventos/<fecha>/era5_sinoptico*.nc y escribe en esa misma carpeta:
    mapas/sinoptico_AAAAMMDD_HHZ.png   (un PNG por pasada, dos paneles)
    serie_punto.csv                    viento 850/500, PMSL (o aprox. desde Z1000 si la fuente es el CDS) en el punto y en el Atlántico
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aemet_informe import config  # noqa: E402

MS_A_KT = 1.943844
G = 9.80665
R_AIRE, T0 = 287.05, 288.15   # PMSL aprox. = 1000 hPa * exp(Z1000_geopotencial / (R*T0))

# Nombres alternativos que aparecen según versión del CDS / cfgrib
ALIAS_COORDS = {
    "valid_time": "time", "pressure_level": "level", "isobaricInhPa": "level",
    "latitude": "lat", "longitude": "lon",
}
ALIAS_VARS = {
    "z": "z", "geopotential": "z",
    "t": "t", "temperature": "t",
    "u": "u", "u_component_of_wind": "u",
    "v": "v", "v_component_of_wind": "v",
    "msl": "msl", "mean_sea_level_pressure": "msl",
}


# ----------------------------------------------------------------- carga ----
def _normalizar(ds: xr.Dataset) -> xr.Dataset:
    ds = ds.rename({k: v for k, v in ALIAS_COORDS.items() if k in ds.variables or k in ds.dims})
    ds = ds.rename({k: v for k, v in ALIAS_VARS.items() if k in ds.data_vars and k != v})
    # dimensiones espurias (number, expver) -> se eliminan
    if "expver" in ds.dims:  # ERA5 + ERA5T mezclados: se queda el que no sea NaN
        ds = ds.reduce(np.nanmax, dim="expver")
    for d in ("number", "expver"):
        if d in ds.dims:
            ds = ds.isel({d: 0}, drop=True)
        elif d in ds.coords:
            ds = ds.drop_vars(d)
    ds = ds.sortby("lat").sortby("lon")
    if "level" in ds.dims:
        ds = ds.sortby("level")
    if "time" in ds.dims:
        ds = ds.sortby("time")
    return ds


def _z1000(ds: xr.Dataset) -> xr.Dataset:
    """Fichero z1000: deja una variable 'z1000' (m2/s2) sin dimensión de nivel."""
    z = ds["z"]
    if "level" in z.dims:
        z = z.sel(level=1000, drop=True)
    elif "level" in z.coords:
        z = z.drop_vars("level")
    return z.to_dataset(name="z1000")


def pmsl_aprox_pa(z1000):
    """PMSL aproximada (Pa) desde el geopotencial a 1000 hPa (m2/s2), atmósfera isoterma T0."""
    return 100000.0 * np.exp(z1000 / (R_AIRE * T0))


def cargar(carpeta: Path) -> xr.Dataset:
    ficheros = sorted(carpeta.glob(f"{config.PREFIJO_NC}*.nc"))
    if not ficheros:
        raise FileNotFoundError(
            f"No hay {config.PREFIJO_NC}*.nc en {carpeta}. "
            "Ejecuta antes: python -m aemet_informe.era5_evento --fecha ... --sinoptico")
    partes = []
    for f in ficheros:
        ds = _normalizar(xr.open_dataset(f))
        partes.append(_z1000(ds) if f.name == config.NC_Z1000 else ds)
    ds = xr.merge(partes, compat="override", join="inner")
    ds.attrs["pmsl_aprox"] = 0
    if "z1000" in ds.data_vars and "msl" not in ds.data_vars:
        ds["msl"] = pmsl_aprox_pa(ds["z1000"])
        ds.attrs["pmsl_aprox"] = 1
    faltan = {"z", "t", "u", "v", "msl"} - set(ds.data_vars)
    if faltan:
        raise KeyError(f"Faltan variables {sorted(faltan)}; encontradas: {list(ds.data_vars)}")
    if "level" not in ds.dims:
        raise KeyError(f"No encuentro la dimensión de nivel; dims: {dict(ds.sizes)}")
    return ds.load()


# --------------------------------------------------------------- cálculo ----
def _bilineal(da: xr.DataArray, lat: float, lon: float) -> xr.DataArray:
    """Interpolación bilineal sin depender de scipy."""
    la, lo = da["lat"].values, da["lon"].values
    if not (la[0] <= lat <= la[-1] and lo[0] <= lon <= lo[-1]):
        raise ValueError(f"Punto ({lat}, {lon}) fuera del dominio "
                         f"lat {la[0]}..{la[-1]}, lon {lo[0]}..{lo[-1]}")
    i = int(np.clip(np.searchsorted(la, lat) - 1, 0, len(la) - 2))
    j = int(np.clip(np.searchsorted(lo, lon) - 1, 0, len(lo) - 2))
    fy = (lat - la[i]) / (la[i + 1] - la[i])
    fx = (lon - lo[j]) / (lo[j + 1] - lo[j])
    c = lambda a, b: da.isel(lat=a, lon=b, drop=True)  # noqa: E731
    return ((1 - fy) * (1 - fx) * c(i, j) + (1 - fy) * fx * c(i, j + 1)
            + fy * (1 - fx) * c(i + 1, j) + fy * fx * c(i + 1, j + 1))


def velocidad_direccion(u, v):
    """Velocidad (misma unidad) y dirección meteorológica de DONDE VIENE (grados)."""
    vel = np.hypot(u, v)
    dir_ = (np.degrees(np.arctan2(-u, -v))) % 360
    return vel, dir_


def serie_punto(ds: xr.Dataset, lat: float, lon: float, lon_atl: float) -> pd.DataFrame:
    filas = {"tiempo_utc": pd.to_datetime(ds["time"].values)}
    for nivel in (850, 500):
        u = _bilineal(ds["u"].sel(level=nivel), lat, lon).values
        v = _bilineal(ds["v"].sel(level=nivel), lat, lon).values
        vel, dir_ = velocidad_direccion(u, v)
        filas[f"viento{nivel}_kt"] = vel * MS_A_KT
        filas[f"dir{nivel}_grados"] = dir_
    msl_p = _bilineal(ds["msl"], lat, lon).values / 100
    msl_a = _bilineal(ds["msl"], lat, lon_atl).values / 100
    filas["pmsl_punto_hpa"] = msl_p
    filas["pmsl_atlantico_hpa"] = msl_a
    filas["dif_atlantico_menos_punto_hpa"] = msl_a - msl_p
    df = pd.DataFrame(filas)
    return df.round({c: 2 for c in df.columns if c != "tiempo_utc"})


# ----------------------------------------------------------------- mapas ----
def _ejes(fig, n, extent):
    """Devuelve (ax, transform_kwargs, es_cartopy)."""
    previos = len(fig.axes)
    try:
        import cartopy.crs as ccrs
        import cartopy.feature as cfeature
        ax = fig.add_subplot(1, 2, n, projection=ccrs.PlateCarree())
        ax.set_extent(extent, crs=ccrs.PlateCarree())
        # color propio (marrón) para que costas y fronteras no se confundan con las isobaras negras
        ax.coastlines(resolution="50m", linewidth=1.0, color="#5b3a14", zorder=8)
        ax.add_feature(cfeature.NaturalEarthFeature("cultural", "admin_0_boundary_lines_land", "50m"),
                       edgecolor="#5b3a14", facecolor="none", linewidth=1.0, zorder=8)
        gl = ax.gridlines(draw_labels=True, linewidth=0.3, color="gray", alpha=0.6)
        gl.top_labels = gl.right_labels = False
        return ax, {"transform": ccrs.PlateCarree()}
    except Exception as e:  # sin cartopy, o sin red para bajar Natural Earth: mapa sin costas
        import warnings
        warnings.warn(f"Mapa sin costas ni fronteras ({type(e).__name__}: {e}). "
                      "Instala cartopy y comprueba que puede descargar Natural Earth.")
        for a in fig.axes[previos:]:  # descarta unos ejes cartopy a medio configurar
            a.remove()
        ax = fig.add_subplot(1, 2, n)
        ax.set_xlim(extent[0], extent[1])
        ax.set_ylim(extent[2], extent[3])
        ax.set_aspect(1 / np.cos(np.radians(np.mean(extent[2:]))))
        ax.grid(True, linewidth=0.3, color="gray", alpha=0.6)
        ax.set_xlabel(config.t("lon"))
        ax.set_ylabel(config.t("lat"))
        return ax, {}


def mapa(ds: xr.Dataset, t, ruta: Path, lat: float, lon: float,
         nombre: str = config.PUNTO_NOMBRE, lon_atl: float = config.LON_ATLANTICO) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    lons, lats = ds["lon"].values, ds["lat"].values
    extent = [lons[0], lons[-1], lats[0], lats[-1]]
    paso = max(1, int(round(1.5 / abs(np.diff(lons[:2])[0]))))  # barbas cada ~1,5°
    sl = slice(None, None, paso)

    s = ds.sel(time=t)
    msl = s["msl"].values / 100
    t850 = s["t"].sel(level=850).values - 273.15
    u850 = s["u"].sel(level=850).values * MS_A_KT
    v850 = s["v"].sel(level=850).values * MS_A_KT
    z500 = s["z"].sel(level=500).values / G / 10  # dam
    vel500 = np.hypot(s["u"].sel(level=500).values, s["v"].sel(level=500).values) * MS_A_KT

    fig = plt.figure(figsize=(17, 7.5), constrained_layout=True)

    # Panel izquierdo: MSLP + T850 + viento 850
    ax1, kw = _ejes(fig, 1, extent)
    tmin, tmax = np.floor(np.nanmin(t850)), np.ceil(np.nanmax(t850))
    cf = ax1.contourf(lons, lats, t850, levels=np.arange(tmin, tmax + 1, 2),
                      cmap="RdYlBu_r", extend="both", alpha=0.85, **kw)
    cs = ax1.contour(lons, lats, msl, levels=np.arange(np.floor(np.nanmin(msl) / 4) * 4,
                                      np.nanmax(msl) + 4, 4),
                     colors="k", linewidths=0.9, **kw)
    ax1.clabel(cs, fmt="%d", fontsize=7)
    ax1.barbs(lons[sl], lats[sl], u850[sl, sl], v850[sl, sl], length=5.2,
              linewidth=0.5, color="0.15", **kw)
    fig.colorbar(cf, ax=ax1, orientation="horizontal", pad=0.04, shrink=0.8,
                 label=config.t("t850"))
    pmsl = config.t("pmsl_aprox" if ds.attrs.get("pmsl_aprox") else "pmsl")
    ax1.set_title(config.t("mapa1", pmsl=pmsl), fontsize=11)

    # Panel derecho: Z500 + velocidad viento 500
    ax2, kw = _ejes(fig, 2, extent)
    cf2 = ax2.contourf(lons, lats, vel500, levels=np.arange(0, 130, 10),
                       cmap="YlGnBu", extend="max", alpha=0.9, **kw)
    cs2 = ax2.contour(lons, lats, z500, levels=np.arange(np.floor(np.nanmin(z500) / 6) * 6,
                                       np.nanmax(z500) + 6, 6),
                      colors="k", linewidths=0.9, **kw)
    ax2.clabel(cs2, fmt="%d", fontsize=7)
    fig.colorbar(cf2, ax=ax2, orientation="horizontal", pad=0.04, shrink=0.8,
                 label=config.t("cb500"))
    ax2.set_title(config.t("mapa2"), fontsize=11)

    for ax in (ax1, ax2):  # punto de estudio
        ax.plot(lon, lat, marker="*", color="magenta", markersize=16,
                markeredgecolor="k", linestyle="none", zorder=10, **kw)
    ax1.plot([lon_atl], [lat], marker="o", color="none",
             markeredgecolor="magenta", markersize=7, linestyle="none", zorder=10, **kw)

    ts = pd.Timestamp(t)
    fig.suptitle(f"ERA5 · {ts:%Y-%m-%d %H:%M} UTC · ★ {nombre}", fontsize=13)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta, dpi=130)
    plt.close(fig)


# ------------------------------------------------------------------ main ----
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--evento", default=config.EVENTO_DEFECTO,
                   help="id de events/<id>.yaml (def. %(default)s)")
    p.add_argument("--fecha", help="AAAA-MM-DD (def. poniente_dia del evento)")
    p.add_argument("--horas", help="horas UTC a dibujar, p. ej. 12 o 0,6,12,18 (def. todas)")
    p.add_argument("--dir", help="carpeta del evento (def. eventos/<fecha>)")
    p.add_argument("--lat", type=float, default=None, help="def. el del evento")
    p.add_argument("--lon", type=float, default=None, help="def. el del evento")
    p.add_argument("--lang", choices=("en", "es"), default="en", help="idioma de las figuras")
    a = p.parse_args(argv)
    config.set_idioma(a.lang)

    ev = config.cargar_evento(a.evento)
    a.fecha = a.fecha or ev.poniente_dia
    a.lat = ev.punto_lat if a.lat is None else a.lat
    a.lon = ev.punto_lon if a.lon is None else a.lon
    carpeta = config.carpeta_evento(a.fecha, a.dir)
    horas = config.parse_horas(a.horas, ev.horas)
    ds = cargar(carpeta)
    ds = ds.sel(time=ds["time"].dt.hour.isin(horas))
    if ds.sizes.get("time", 0) == 0:
        raise SystemExit(f"Ninguna de las horas {horas} está en los datos.")

    serie = serie_punto(ds, a.lat, a.lon, ev.lon_atlantico)
    csv = carpeta / "serie_punto.csv"
    serie.to_csv(csv, index=False)
    print(f"[mapas] {csv}")

    for t in ds["time"].values:
        ts = pd.Timestamp(t)
        ruta = carpeta / "mapas" / f"sinoptico_{ts:%Y%m%d_%H}Z.png"
        mapa(ds, t, ruta, a.lat, a.lon, ev.punto_nombre, ev.lon_atlantico)
        print(f"[mapas] {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
