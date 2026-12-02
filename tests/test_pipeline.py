"""Prueba de humo con datos sintéticos (sin CDS): pytest -q"""
from pathlib import Path

import pandas as pd

from aemet_informe import corte_foehn, mapas_sinopticos
from tests import sinteticos


def test_pipeline(tmp_path: Path):
    sinteticos.sinoptico(tmp_path)
    sinteticos.foehn(tmp_path)
    assert mapas_sinopticos.main(["--fecha", "2026-07-25", "--dir", str(tmp_path), "--horas", "12"]) == 0
    assert corte_foehn.main(["--fecha", "2026-07-25", "--dir", str(tmp_path), "--horas", "12"]) == 0
    assert list((tmp_path / "mapas").glob("*.png")) and list((tmp_path / "cortes").glob("*.png"))
    df = pd.read_csv(tmp_path / "serie_superficie.csv")
    assert df["hr_pct"].between(0, 100).all()


def test_humedad_relativa():
    assert abs(corte_foehn.humedad_relativa(293.15, 293.15) - 100) < 1e-6


def test_descarga_paralela_conserva_lo_descargado(tmp_path: Path):
    import pytest

    from aemet_informe import era5_evento

    class Falso:
        def retrieve(self, dataset, peticion, destino):
            if "single" in dataset:
                raise RuntimeError("cola caída")
            Path(destino).write_bytes(b"x")

    trabajos = [("a.nc", "reanalysis-era5-pressure-levels", {}),
                ("b.nc", "reanalysis-era5-single-levels", {})]
    with pytest.raises(SystemExit):
        era5_evento._ejecutar(Falso, trabajos, tmp_path, False)
    assert (tmp_path / "a.nc").exists() and not (tmp_path / "b.nc").exists()


def test_era5_main_llama_a_descargar(monkeypatch, tmp_path: Path):
    """Regresión: main() debe existir y pasar --foehn/--sinoptico a descargar()."""
    from aemet_informe import era5_evento

    llamadas = []
    monkeypatch.setattr(era5_evento, "descargar", lambda *a: llamadas.append(a))
    assert era5_evento.main(["--fecha", "2026-07-25", "--sinoptico", "--foehn",
                             "--dias-previos", "2", "--dir", str(tmp_path)]) == 0
    assert llamadas and llamadas[0][-2:] == (True, True)
