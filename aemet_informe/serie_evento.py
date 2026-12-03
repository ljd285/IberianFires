"""Gráfico de la evolución en el punto (T2m, HR, viento, gradiente) a partir de los CSV.

Uso:
    python -m aemet_informe.serie_evento --fecha 2026-07-25
Lee serie_superficie.csv y serie_punto.csv de eventos/<fecha>/ y escribe serie_evento.png.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aemet_informe import config  # noqa: E402


def figura(sup: pd.DataFrame, sin: pd.DataFrame, ruta: Path, fecha: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = pd.to_datetime(sup["tiempo_utc"])
    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True, constrained_layout=True)
    ax[0].plot(t, sup["t2m_c"], "o-", color="tab:red", label="T2m (°C)")
    ax0b = ax[0].twinx()
    ax0b.plot(t, sup["hr_pct"], "s-", color="tab:blue", label=config.t("hr"))
    ax[0].set_ylabel("T2m (°C)", color="tab:red")
    ax0b.set_ylabel(config.t("hr"), color="tab:blue")
    ax0b.set_ylim(0, 100)
    ax[1].plot(t, sup["viento10_kt"], "o-", color="tab:green", label="V10 (kt)")
    ax[1].plot(t, sin["viento850_kt"], "s-", color="tab:purple", label="V850 (kt)")
    ax[1].plot(t, sin["viento500_kt"], "^-", color="0.3", label="V500 (kt)")
    ax[1].set_ylabel(config.t("viento"))
    ax[1].legend(loc="upper left", fontsize=8)
    ax[2].plot(t, sin["dif_atlantico_menos_punto_hpa"], "o-", color="k")
    ax[2].set_ylabel(config.t("dif"))
    for a in ax:
        a.grid(True, linewidth=0.3)
    fig.suptitle(config.t("serie_sup", punto=config.PUNTO_NOMBRE, fecha=fecha), fontsize=13)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta, dpi=130)
    plt.close(fig)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fecha", required=True)
    p.add_argument("--dir")
    p.add_argument("--lang", choices=("en", "es"), default="en", help="idioma de las figuras")
    a = p.parse_args(argv)
    config.set_idioma(a.lang)
    c = config.carpeta_evento(a.fecha, a.dir)
    sup, sin = pd.read_csv(c / "serie_superficie.csv"), pd.read_csv(c / "serie_punto.csv")
    ruta = c / "serie_evento.png"
    figura(sup, sin, ruta, a.fecha)
    print(f"[serie] {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
