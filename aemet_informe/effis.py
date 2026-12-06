"""Perímetro del incendio del evento desde la API pública de EFFIS (sin clave).

Uso:
    python -m aemet_informe.effis --fecha 2026-07-25 [--lang en|es]

Busca incendios de España del día (y el siguiente) y elige el mayor cuya caja contiene el punto
de referencia. Escribe en eventos/<fecha>/:
    effis_incendio.geojson   perímetro (EPSG:4326)
    effis_resumen.json       id, municipio, inicio (hora local), área (ha), última actualización
    effis_perimetro.png      mapa del perímetro y del punto de referencia
EFFIS es un producto de Copernicus EMS; el perímetro puede cambiar con las actualizaciones.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import requests

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aemet_informe import config  # noqa: E402

API = "https://api.effis.emergency.copernicus.eu/rest/2/burntareas/current/"


def _pedir(params: dict, sesion=None) -> list[dict]:
    """Recorre la paginación de la API (limit/offset)."""
    get = (sesion or requests).get
    out, url, p = [], API, {**params, "limit": 100}
    while url:
        r = get(url, params=p, timeout=60)
        r.raise_for_status()
        d = r.json()
        out += d["results"]
        url, p = d.get("next"), None
    return out


MARGEN = 0.1  # grados: el punto puede quedar justo fuera de la caja del perímetro


def _dist_bbox(bbox, lat: float, lon: float) -> float:
    w, s, e, n = bbox
    return max(w - lon, 0, lon - e, s - lat, 0, lat - n)


def buscar(fecha: str, lat: float, lon: float, sesion=None) -> tuple[dict, list[dict]]:
    """Devuelve (incendio del evento, otros incendios del día)."""
    d0 = date.fromisoformat(fecha)
    todos = _pedir({"country": "ES", "firedate__gte": d0.isoformat(),
                    "firedate__lte": (d0 + timedelta(days=1)).isoformat()}, sesion)
    dentro = [f for f in todos if _dist_bbox(f["bbox"], lat, lon) <= MARGEN]
    if not dentro:
        raise LookupError(f"EFFIS: ningún incendio del {fecha} a menos de {MARGEN}° de ({lat}, {lon}).")
    evento = max(dentro, key=lambda f: f["area_ha"])
    return evento, [f for f in todos if f["id"] != evento["id"]]


def resumen(f: dict) -> dict:
    return {k: f.get(k) for k in ("id", "commune", "province", "firedate", "area_ha", "lastupdate")}


def geojson(f: dict) -> dict:
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": f["shape"], "properties": resumen(f)}]}


def _anillos(shape: dict):
    polis = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
    for poli in polis:
        for anillo in poli:
            yield anillo


def _costa(ax, bbox, margen: float = 0.3) -> None:
    """Línea de costa (Natural Earth 10 m, vía cartopy) para dar referencia al perímetro."""
    try:
        import cartopy.io.shapereader as shp
        from matplotlib.collections import LineCollection

        w, s, e, n = bbox
        lineas = []
        for g in shp.Reader(shp.natural_earth(resolution="10m", category="physical",
                                              name="coastline")).geometries():
            if g.bounds[2] < w - margen or g.bounds[0] > e + margen \
                    or g.bounds[3] < s - margen or g.bounds[1] > n + margen:
                continue
            for parte in getattr(g, "geoms", [g]):
                lineas.append(list(parte.coords))
        ax.add_collection(LineCollection(lineas, colors="#5b3a14", linewidths=1.2, zorder=3,
                                     label=config.t("effis_costa")))
    except Exception as ex:  # sin cartopy o sin red para bajar Natural Earth
        import warnings
        warnings.warn(f"Mapa EFFIS sin línea de costa ({type(ex).__name__}: {ex})")


def figura(f: dict, ruta: Path, lat: float, lon: float, margen: float = 0.12) -> None:
    """Perímetro sobre cuadrícula lon/lat; `margen` (grados) controla el zoom y cuánta costa entra."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from matplotlib.patches import Polygon

    fig, ax = plt.subplots(figsize=(6.5, 6.5), constrained_layout=True)
    for a in _anillos(f["shape"]):
        ax.add_patch(Polygon(a, closed=True, facecolor="#d95f02", edgecolor="#7f2704",
                             alpha=0.6, linewidth=1))
    _costa(ax, f["bbox"], margen + 0.3)
    ax.plot(lon, lat, marker="*", color="k", markersize=14, linestyle="", zorder=5,
            label=config.t("effis_punto", punto=config.PUNTO_NOMBRE))
    w, s, e, n = f["bbox"]
    m = margen
    ax.set_xlim(w - m, e + m)
    ax.set_ylim(s - m, n + m)
    ax.set_aspect(1 / np.cos(np.radians(lat)))   # lon/lat con escala local aproximada
    ax.set_xlabel(config.t("lon"))
    ax.set_ylabel(config.t("lat"))
    ax.grid(True, linewidth=0.3)
    ax.legend(loc="lower left", fontsize=9)
    ax.set_title(config.t("effis_t", commune=f["commune"], area=f["area_ha"],
                          inicio=pd.Timestamp(f["firedate"])), fontsize=10)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta, dpi=140)
    plt.close(fig)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fecha", required=True, help="AAAA-MM-DD")
    p.add_argument("--dir", help="carpeta del evento (def. eventos/<fecha>)")
    p.add_argument("--lat", type=float, default=config.PUNTO_LAT)
    p.add_argument("--lon", type=float, default=config.PUNTO_LON)
    p.add_argument("--lang", choices=("en", "es"), default="en")
    a = p.parse_args(argv)
    config.set_idioma(a.lang)

    carpeta = config.carpeta_evento(a.fecha, a.dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    f, otros = buscar(a.fecha, a.lat, a.lon)
    (carpeta / "effis_incendio.geojson").write_text(json.dumps(geojson(f)))
    res = {**resumen(f), "otros_incendios_dia": len(otros)}
    (carpeta / "effis_resumen.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    figura(f, carpeta / "effis_perimetro.png", a.lat, a.lon)                  # zoom al incendio
    figura(f, carpeta / "effis_regional.png", a.lat, a.lon, margen=0.9)       # más costa de contexto
    print(f"[effis] {res['commune']} id={res['id']} {res['area_ha']} ha inicio {res['firedate']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
