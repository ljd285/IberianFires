"""Corte vertical Atlántico→Mediterráneo a la latitud del punto (mecanismo Föhn/poniente).

Uso:
    python -m aemet_informe.corte_foehn --fecha 2026-07-25 [--horas 12]

Lee eventos/<fecha>/era5_foehn_*.nc (era5_evento.py --foehn) y escribe:
    cortes/foehn_AAAAMMDD_HHZ.png   θ, |V|, orografía + T2m/HR/viento 10 m en superficie
    serie_superficie.csv            T2m, HR, viento 10 m en el punto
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
from aemet_informe.mapas_sinopticos import (  # noqa: E402
    ALIAS_COORDS, MS_A_KT, G, _normalizar, velocidad_direccion)

ALIAS_FOEHN = {
    "u10": "u10", "10m_u_component_of_wind": "u10",
    "v10": "v10", "10m_v_component_of_wind": "v10",
    "t2m": "t2m", "2m_temperature": "t2m",
    "d2m": "d2m", "2m_dewpoint_temperature": "d2m",
    "sp": "sp", "surface_pressure": "sp",
    "q": "q", "specific_humidity": "q",
}
KAPPA = 0.2854  # R/cp


# ----------------------------------------------------------------- carga ----
def _abrir(ruta: Path, renombrar_z: str | None = None) -> xr.Dataset:
    ds = xr.open_dataset(ruta)
    ds = ds.rename({k: v for k, v in ALIAS_FOEHN.items() if k in ds.data_vars and k != v})
    if renombrar_z and "z" in ds.data_vars:
        ds = ds.rename({"z": renombrar_z})
    return _normalizar(ds)


def cargar(carpeta: Path) -> tuple[xr.Dataset, xr.Dataset]:
    """Devuelve (niveles, superficie); en superficie 'z' pasa a 'zs' (geopotencial orográfico)."""
    f_niv, f_sup = carpeta / config.NC_FOEHN_NIVELES, carpeta / config.NC_FOEHN_SUPERFICIE
    for f in (f_niv, f_sup):
        if not f.exists():
            raise FileNotFoundError(
                f"Falta {f}. Ejecuta antes: python -m aemet_informe.era5_evento --fecha ... --foehn")
    niv, sup = _abrir(f_niv), _abrir(f_sup, renombrar_z="zs")
    faltan = ({"z", "t", "u", "v", "q"} - set(niv.data_vars)) | \
             ({"u10", "v10", "t2m", "d2m", "sp", "zs"} - set(sup.data_vars))
    if faltan:
        raise KeyError(f"Faltan variables {sorted(faltan)}")
    return niv.load(), sup.load()


# --------------------------------------------------------------- cálculo ----
def humedad_relativa(t_k, td_k):
    """HR (%) con Magnus a partir de T y Td (K)."""
    a, b = 17.625, 243.04
    t, td = t_k - 273.15, td_k - 273.15
    return 100.0 * np.exp(a * td / (b + td) - a * t / (b + t))


def theta(t_k, p_hpa):
    return t_k * (1000.0 / p_hpa) ** KAPPA


def corte(niv: xr.Dataset, sup: xr.Dataset, t, lat: float) -> dict:
    """Extrae el corte (lon × nivel) en la fila de latitud más cercana a `lat`."""
    n = niv.sel(time=t).sel(lat=lat, method="nearest")
    s = sup.sel(time=t).sel(lat=lat, method="nearest")
    p = n["level"].values.astype(float)
    T = n["t"].values                              # (nivel, lon)
    vel = np.hypot(n["u"].values, n["v"].values)
    th = theta(T, p[:, None])
    # nivel bajo el suelo: p > presión en superficie
    suelo = p[:, None] > (s["sp"].values[None, :] / 100.0)
    return {
        "lon": n["lon"].values, "p": p,
        "theta": np.where(suelo, np.nan, th),
        "vel_kt": np.where(suelo, np.nan, vel * MS_A_KT),
        "q": np.where(suelo, np.nan, n["q"].values * 1000.0),   # g/kg
        "sp_hpa": s["sp"].values / 100.0,
        "orog_m": s["zs"].values / G,
        "t2m_c": s["t2m"].values - 273.15,
        "hr": humedad_relativa(s["t2m"].values, s["d2m"].values),
        "v10_kt": np.hypot(s["u10"].values, s["v10"].values) * MS_A_KT,
    }


def serie_superficie(sup: xr.Dataset, lat: float, lon: float) -> pd.DataFrame:
    s = sup.sel(lat=lat, lon=lon, method="nearest")
    vel, dir_ = velocidad_direccion(s["u10"].values, s["v10"].values)
    df = pd.DataFrame({
        "tiempo_utc": pd.to_datetime(s["time"].values),
        "t2m_c": s["t2m"].values - 273.15,
        "hr_pct": humedad_relativa(s["t2m"].values, s["d2m"].values),
        "viento10_kt": vel * MS_A_KT,
        "dir10_grados": dir_,
    })
    return df.round({c: 2 for c in df.columns if c != "tiempo_utc"})


# ------------------------------------------------------------------ figura ----
def figura(c: dict, t, ruta: Path, lat: float, lon: float,
           nombre: str = config.PUNTO_NOMBRE) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(12, 8.5), sharex=True, constrained_layout=True,
        gridspec_kw={"height_ratios": [3, 1.6]})
    X, P = np.meshgrid(c["lon"], c["p"])

    vmax = max(60.0, float(np.nanmax(c["vel_kt"])))
    cf = ax1.contourf(X, P, c["vel_kt"], levels=np.arange(0, vmax + 10, 10),
                      cmap="YlGnBu", extend="max")
    cs = ax1.contour(X, P, c["theta"], levels=np.arange(280, 340, 2),
                     colors="k", linewidths=0.8)
    ax1.clabel(cs, fmt="%d", fontsize=7)
    ax1.fill_between(c["lon"], c["sp_hpa"], 1050, color="0.35", zorder=5)  # orografía
    ax1.axvline(lon, color="magenta", linewidth=1.2, linestyle="--", zorder=6)
    ax1.set_ylim(1020, 500)
    ax1.set_ylabel(config.t("presion"))
    ax1.set_title(config.t("corte_t"))
    fig.colorbar(cf, ax=ax1, orientation="vertical", pad=0.01, label="|V| (kt)")

    ax2.plot(c["lon"], c["t2m_c"], color="tab:red", label="T2m (°C)")
    ax2.set_ylabel("T2m (°C)", color="tab:red")
    ax3 = ax2.twinx()
    ax3.plot(c["lon"], c["hr"], color="tab:blue", label=config.t("hr"))
    ax3.plot(c["lon"], c["v10_kt"], color="tab:green", label="V10 (kt)")
    ax3.set_ylabel(config.t("hr_v10"))
    ax3.set_ylim(0, 100)
    ax3.legend(loc="upper left", fontsize=8)
    ax2.axvline(lon, color="magenta", linewidth=1.2, linestyle="--")
    ax2.set_xlabel(config.t("lon"))
    ax2.grid(True, linewidth=0.3)

    ts = pd.Timestamp(t)
    fig.suptitle(config.t("corte_sup", lat=lat, ts=ts, punto=nombre), fontsize=13)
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
    p.add_argument("--horas", help="horas UTC a dibujar (def. todas)")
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
    niv, sup = cargar(carpeta)
    tiempos = [t for t in niv["time"].values if pd.Timestamp(t).hour in horas]
    if not tiempos:
        raise SystemExit(f"Ninguna de las horas {horas} está en los datos.")

    csv = carpeta / "serie_superficie.csv"
    serie_superficie(sup, a.lat, a.lon).to_csv(csv, index=False)
    print(f"[foehn] {csv}")
    for t in tiempos:
        ts = pd.Timestamp(t)
        ruta = carpeta / "cortes" / f"foehn_{ts:%Y%m%d_%H}Z.png"
        figura(corte(niv, sup, t, a.lat), t, ruta, a.lat, a.lon, ev.punto_nombre)
        print(f"[foehn] {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
