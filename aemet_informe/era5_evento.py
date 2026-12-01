"""Descarga de ERA5 para un evento.

Uso:
    python -m aemet_informe.era5_evento --fecha 2026-07-25 --sinoptico

Con --sinoptico deja en eventos/<fecha>/ dos NetCDF:
    era5_sinoptico_niveles.nc     z, t, u, v en 500 y 850 hPa
    era5_sinoptico_superficie.nc  msl (presión a nivel del mar)

Requiere credenciales del CDS (~/.cdsapirc), ver https://cds.climate.copernicus.eu
"""
from __future__ import annotations

import argparse
import shutil
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

if __package__ in (None, ""):  # ejecución directa: python era5_evento.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aemet_informe import config  # noqa: E402


def _dias(fecha: str, previos: int) -> list[date]:
    d0 = date.fromisoformat(fecha)
    return [d0 - timedelta(days=k) for k in range(previos, -1, -1)]


def _peticion_base(dias: list[date], horas, area) -> dict:
    return {
        "product_type": ["reanalysis"],
        "year": sorted({f"{d.year:04d}" for d in dias}),
        "month": sorted({f"{d.month:02d}" for d in dias}),
        "day": sorted({f"{d.day:02d}" for d in dias}),
        "time": [f"{h:02d}:00" for h in horas],
        "area": list(area),  # N, W, S, E
        "data_format": "netcdf",
        "download_format": "unarchived",
    }


def _descomprimir_si_zip(destino: Path) -> None:
    """El CDS nuevo a veces devuelve un .zip aunque se pida unarchived."""
    if not zipfile.is_zipfile(destino):
        return
    tmp = destino.with_suffix(".zip")
    destino.rename(tmp)
    with zipfile.ZipFile(tmp) as z:
        ncs = [n for n in z.namelist() if n.endswith(".nc")]
        if len(ncs) == 1:
            with z.open(ncs[0]) as src, open(destino, "wb") as out:
                shutil.copyfileobj(src, out)
        else:  # varias partes (instant/accum): se dejan con sufijo
            for n in ncs:
                z.extract(n, destino.parent)
                (destino.parent / n).rename(
                    destino.with_name(f"{destino.stem}_{Path(n).stem}.nc"))
    tmp.unlink()


def descargar_sinoptico(fecha: str, carpeta: Path, horas, area, previos: int, forzar: bool):
    import cdsapi  # import tardío: el resto del módulo no lo necesita

    carpeta.mkdir(parents=True, exist_ok=True)
    dias = _dias(fecha, previos)
    base = _peticion_base(dias, horas, area)
    cliente = cdsapi.Client()

    trabajos = [
        (config.NC_NIVELES, "reanalysis-era5-pressure-levels", {
            **base,
            "variable": ["geopotential", "temperature",
                         "u_component_of_wind", "v_component_of_wind"],
            "pressure_level": [str(n) for n in config.NIVELES],
        }),
        (config.NC_SUPERFICIE, "reanalysis-era5-single-levels", {
            **base,
            "variable": ["mean_sea_level_pressure"],
        }),
    ]
    for nombre, dataset, peticion in trabajos:
        destino = carpeta / nombre
        if destino.exists() and not forzar:
            print(f"[era5] ya existe {destino} (usa --forzar para rehacer)")
            continue
        print(f"[era5] descargando {dataset} -> {destino}")
        cliente.retrieve(dataset, peticion, str(destino))
        _descomprimir_si_zip(destino)
    print(f"[era5] listo: {carpeta}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fecha", required=True, help="AAAA-MM-DD")
    p.add_argument("--sinoptico", action="store_true",
                   help="descarga niveles 500/850 hPa y presión a nivel del mar")
    p.add_argument("--horas", help="horas UTC separadas por comas (def. 0,6,12,18)")
    p.add_argument("--dias-previos", type=int, default=0,
                   help="días anteriores a incluir (def. 0)")
    p.add_argument("--area", type=float, nargs=4, metavar=("N", "W", "S", "E"),
                   default=config.AREA_SINOPTICA)
    p.add_argument("--dir", help="carpeta del evento (def. eventos/<fecha>)")
    p.add_argument("--forzar", action="store_true", help="redescargar aunque exista")
    a = p.parse_args(argv)

    date.fromisoformat(a.fecha)  # valida el formato
    if not a.sinoptico:
        p.error("de momento solo está implementado --sinoptico")
    descargar_sinoptico(a.fecha, config.carpeta_evento(a.fecha, a.dir),
                        config.parse_horas(a.horas), a.area, a.dias_previos, a.forzar)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
