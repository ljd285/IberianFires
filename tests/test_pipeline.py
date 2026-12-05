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


def test_evento_yaml():
    from aemet_informe import config
    ev = config.cargar_evento("vall_duixo_2026")
    assert ev.poniente_dia == "2026-07-25" and ev.hectareas == 9599
    assert (ev.punto_lat, ev.punto_lon) == (config.PUNTO_LAT, config.PUNTO_LON)
    n, w, s, e = ev.area_foehn
    assert n > s and w < e and abs((n + s) / 2 - ev.punto_lat) < 1e-9
    assert {x["idema"] for x in ev.estaciones["aemet"]} == {"8500A", "8446Y"}


def test_evento_inexistente():
    import pytest
    from aemet_informe import config
    with pytest.raises(SystemExit):
        config.cargar_evento("no_existe")


def test_cli_con_evento(tmp_path: Path):
    sinteticos.sinoptico(tmp_path)
    assert mapas_sinopticos.main(["--evento", "vall_duixo_2026", "--dir", str(tmp_path), "--horas", "12"]) == 0
