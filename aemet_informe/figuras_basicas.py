"""Figuras sencillas (en inglés) para la presentación básica.

Uso:
    python -m aemet_informe.figuras_basicas --fecha 2026-07-25
Lee los CSV y NetCDF de eventos/<fecha>/ y escribe en eventos/<fecha>/basico/:
    mediodia.png   barras de T, HR y viento a las 12 UTC de los tres últimos días
    viento_oeste.png  flechas de viento a 850 hPa (~1,5 km) sobre Iberia
    foehn_esquema.png esquema (sin datos) de cómo el aire sube, baja y se calienta
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aemet_informe import config, mapas_sinopticos  # noqa: E402

KT_A_KMH = 1.852
NARANJA, GRIS = "#d95f02", "#9aa5b1"
MARRON = "#5b3a14"


def mediodia(sup: pd.DataFrame, ruta: Path, dias: int = 3) -> pd.DataFrame:
    """Barras de T2m, HR y viento 10 m a las 12 UTC; el último día va resaltado."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    d = sup.assign(t=pd.to_datetime(sup["tiempo_utc"]))
    d = d[d["t"].dt.hour == 12].sort_values("t").tail(dias)
    if d.empty:
        raise SystemExit("No hay datos de las 12 UTC en serie_superficie.csv")
    etiquetas = [f"{t:%-d %b}" for t in d["t"]]
    colores = [GRIS] * (len(d) - 1) + [NARANJA]
    paneles = [("Temperature (°C)", d["t2m_c"]),
               ("Relative humidity (%)", d["hr_pct"]),
               ("Wind at 10 m (km/h)", d["viento10_kt"] * KT_A_KMH)]

    fig, axs = plt.subplots(1, 3, figsize=(12, 4.6), constrained_layout=True)
    for ax, (titulo, valores) in zip(axs, paneles):
        barras = ax.bar(etiquetas, valores, color=colores, width=0.6)
        ax.bar_label(barras, fmt="%.0f", fontsize=16, fontweight="bold", padding=3)
        ax.set_title(titulo, fontsize=16)
        ax.set_ylim(0, max(valores) * 1.2)
        ax.tick_params(axis="x", labelsize=14)
        ax.tick_params(axis="y", labelsize=12)
        for lado in ("top", "right"):
            ax.spines[lado].set_visible(False)
    fig.suptitle(f"{config.PUNTO_NOMBRE}, 14:00 local time (12:00 UTC)", fontsize=16)
    fig.text(0.5, -0.07, "ERA5 model values at the reference point (about 25 km grid), not station measurements",
             ha="center", fontsize=11, color="0.35")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return d


def viento_oeste(carpeta: Path, fecha: str, ruta: Path, lat: float, lon: float, hora: int = 12,
                 area=(48.0, -15.0, 33.0, 7.0)) -> None:
    """Flechas de viento a 850 hPa: una sola variable, fácil de leer."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ds = mapas_sinopticos.cargar(carpeta)
    ds = ds.sel(time=ds["time"].dt.hour == hora)
    dia = pd.Timestamp(fecha).date()
    ds = ds.sel(time=[t for t in ds["time"].values if pd.Timestamp(t).date() == dia])
    if ds.sizes.get("time", 0) == 0:
        raise SystemExit(f"No hay datos de las {hora:02d} UTC del {fecha}")
    s = ds.isel(time=0)
    n, w, s_, e = area
    s = s.sel(lat=slice(s_, n), lon=slice(w, e))
    paso = max(1, int(round(1.0 / abs(float(s["lon"][1] - s["lon"][0])))))
    u = s["u"].sel(level=850).values[::paso, ::paso] * 3.6
    v = s["v"].sel(level=850).values[::paso, ::paso] * 3.6
    lons, lats = s["lon"].values[::paso], s["lat"].values[::paso]

    try:
        import cartopy.crs as ccrs
        fig = plt.figure(figsize=(8.2, 6.6), constrained_layout=True)
        ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
        ax.set_extent([w, e, s_, n], crs=ccrs.PlateCarree())
        ax.coastlines(resolution="50m", linewidth=1.0, color=MARRON)
        import cartopy.feature as cfeature
        ax.add_feature(cfeature.NaturalEarthFeature("cultural", "admin_0_boundary_lines_land", "50m"),
                       edgecolor=MARRON, facecolor="none", linewidth=1.0)
        kw = {"transform": ccrs.PlateCarree()}
    except Exception as ex:  # sin cartopy o sin red: se dibuja sin costas
        import warnings
        warnings.warn(f"Mapa de viento sin costas ni fronteras ({type(ex).__name__}: {ex})")
        fig, ax = plt.subplots(figsize=(8.2, 6.6), constrained_layout=True)
        ax.set_xlim(w, e)
        ax.set_ylim(s_, n)
        kw = {}
    ax.set_facecolor("#eaf2fa")
    q = ax.quiver(lons, lats, u, v, np.hypot(u, v), cmap="YlOrRd", scale=900, width=0.004,
                  clim=(0, 60), **kw)
    ax.quiverkey(q, 0.86, 0.06, 40, "40 km/h", labelpos="E", fontproperties={"size": 12})
    ax.plot(lon, lat, marker="*", color="magenta", markersize=22, markeredgecolor="k",
            linestyle="none", zorder=10, **kw)
    ax.text(lon + 0.35, lat + 0.55, config.PUNTO_NOMBRE, fontsize=14, fontweight="bold", zorder=11,
            bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "none", "pad": 2}, **kw)
    ax.text(0.03, 0.04, "ATLANTIC", transform=ax.transAxes, fontsize=16, color="#2b5d8a",
            fontweight="bold")
    fig.colorbar(q, ax=ax, orientation="horizontal", shrink=0.7, pad=0.02, label="Wind speed (km/h)")
    ax.set_title(f"Wind about 1.5 km up · {fecha} · {hora + 2:02d}:00 local time", fontsize=14)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta, dpi=140)
    plt.close(fig)


def foehn_esquema(ruta: Path) -> None:
    """Esquema sin datos del efecto Föhn (aire que sube, pierde humedad, baja y se calienta)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Ellipse

    x = np.array([0.9, 1.8, 3.4, 5.0, 6.3, 7.6, 8.6])
    h = np.array([0.05, 0.15, 1.1, 2.3, 1.2, 0.6, 0.0])
    xs = np.linspace(0.9, 8.6, 300)
    hs = np.interp(xs, x, h)

    fig, ax = plt.subplots(figsize=(11, 5.6), constrained_layout=True)
    ax.fill_between([0, 10], -0.9, 0.0, color="#9cc3e6")                 # mar
    ax.fill_between(xs, -0.9, hs, color="#8c7b5a")                       # tierra
    ax.add_patch(Ellipse((4.1, 2.75), 2.2, 0.6, color="white", ec="0.6", zorder=3))
    ax.text(4.1, 2.75, "clouds, rain", ha="center", va="center", fontsize=12, color="0.35", zorder=4)

    def flecha(p0, p1, rad, color):
        ax.annotate("", xy=p1, xytext=p0, zorder=5,
                    arrowprops={"arrowstyle": "-|>", "lw": 4, "color": color,
                                "connectionstyle": f"arc3,rad={rad}", "mutation_scale": 28})
    flecha((0.3, 0.9), (4.7, 3.5), -0.25, "#2b7bba")     # sube y se enfría
    flecha((5.3, 3.5), (9.3, 1.2), -0.25, "#d73027")     # baja y se calienta
    ax.text(0.1, 5.35, "1  Moist air is forced up the mountains:\n    it cools and drops its water",
            fontsize=14, color="#1f5f93", fontweight="bold", va="top")
    ax.text(9.9, 5.35, "2  The air sinks on the other side:\n    it warms by about 10 °C per km",
            fontsize=14, color="#b2231b", fontweight="bold", va="top", ha="right")
    ax.text(9.9, 0.8, "3  Hot, dry, strong wind\n    reaches the coast",
            fontsize=14, color="#b2231b", fontweight="bold", ha="right", va="top")
    ax.text(0.45, -0.45, "ATLANTIC", ha="center", fontsize=12, fontweight="bold", color="#1f4e79")
    ax.text(9.3, -0.45, "MEDITERRANEAN", ha="center", fontsize=12, fontweight="bold", color="#1f4e79")
    ax.text(5.0, 0.55, "MOUNTAINS", ha="center", fontsize=12, fontweight="bold", color="white")
    ax.text(0.1, 4.2, "WEST", fontsize=13, fontweight="bold", color="0.35")
    ax.text(9.9, 4.2, "EAST", fontsize=13, fontweight="bold", color="0.35", ha="right")
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.9, 5.4)
    ax.axis("off")
    fig.text(0.5, 0.965, "Schematic, not to scale", ha="center", fontsize=11, color="0.4")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta, dpi=140)
    plt.close(fig)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--evento", default=config.EVENTO_DEFECTO)
    p.add_argument("--fecha", help="AAAA-MM-DD (def. poniente_dia del evento)")
    p.add_argument("--dir", help="carpeta del evento (def. eventos/<fecha>)")
    a = p.parse_args(argv)
    ev = config.cargar_evento(a.evento)
    fecha = a.fecha or ev.poniente_dia
    c = config.carpeta_evento(fecha, a.dir)
    out = c / "basico"
    sup = pd.read_csv(c / "serie_superficie.csv")
    mediodia(sup, out / "mediodia.png")
    viento_oeste(c, fecha, out / "viento_oeste.png", ev.punto_lat, ev.punto_lon)
    foehn_esquema(out / "foehn_esquema.png")
    for n in ("mediodia", "viento_oeste", "foehn_esquema"):
        print(f"[basico] {out / (n + '.png')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
