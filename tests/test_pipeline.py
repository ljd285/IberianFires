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
    assert era5_evento.main(["--fecha", "2026-07-25", "--sinoptico", "--foehn", "--fuente", "cds",
                             "--dias-previos", "2", "--dir", str(tmp_path)]) == 0
    assert llamadas and llamadas[0][-3:-1] == (True, True)


def test_arco_escribe_netcdf_compatibles(tmp_path: Path):
    """Un Dataset estilo ARCO (lon 0-360, lat 90->-90) produce los NetCDF que leen mapas y corte."""
    from datetime import date

    from aemet_informe import era5_arco

    ds = sinteticos.arco(horas=(0, 12))
    era5_arco.escribir_evento(ds, [date(2026, 7, 25)], (12,), config_area(), tmp_path, False,
                              sinoptico=True, foehn=True)
    assert mapas_sinopticos.main(["--fecha", "2026-07-25", "--dir", str(tmp_path)]) == 0
    assert corte_foehn.main(["--fecha", "2026-07-25", "--dir", str(tmp_path)]) == 0
    df = pd.read_csv(tmp_path / "serie_punto.csv")
    assert len(df) == 1 and df["pmsl_punto_hpa"].between(900, 1100).all()


def config_area():
    from aemet_informe import config
    return config.AREA_SINOPTICA


def test_patron_fechas_pptx():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen", Path(__file__).resolve().parents[1] / "informe/generar_pptx.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    assert gen._patron("m/s_{T-48}_12Z_{T-24}_{T0}", "2026-07-25") == "m/s_20260723_12Z_20260724_20260725"


def test_fuentes_coherentes():
    import yaml

    raiz = Path(__file__).resolve().parents[1]
    fuentes = yaml.safe_load((raiz / "refs/fuentes.yml").read_text(encoding="utf-8"))["fuentes"]
    ids = [f["id"] for f in fuentes]
    assert len(ids) == len(set(ids))
    assert all(f["verificada"] in (True, False, "parcial") for f in fuentes)
    assert [f["nivel"] for f in fuentes] == sorted((f["nivel"] for f in fuentes),
                                                   key=["oficial", "cientifica", "operativa"].index)
    diap = yaml.safe_load((raiz / "informe/diapositivas.yml").read_text(encoding="utf-8"))["diapositivas"]
    usados = {i for d in diap for i in d.get("fuentes", [])}
    assert usados <= set(ids)


def test_comprobar_compara_titulos():
    import importlib.util

    spec = importlib.util.spec_from_file_location("comp", Path(__file__).resolve().parents[1] / "refs/comprobar.py")
    comp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(comp)
    assert comp.parecido("Exploring the atmospheric conditions increasing fire danger in the Iberian Peninsula",
                         "Exploring the atmospheric conditions increasing fire danger in the Iberian Peninsula.") > 0.95
    assert comp.parecido("Millán 1998 fire", "Calheiros recent evolution of burnt areas") < 0.5


def test_effis(tmp_path: Path):
    from aemet_informe import effis

    ring = [[-0.30, 39.83], [-0.20, 39.83], [-0.20, 39.95], [-0.30, 39.95], [-0.30, 39.83]]
    grande = {"id": 1, "commune": "Nules", "province": "Castellón", "area_ha": 9222,
              "firedate": "2026-07-25T09:09:00+02:00", "lastupdate": "2026-07-26T08:55:00+02:00",
              "bbox": [-0.30, 39.83, -0.20, 39.95],
              "shape": {"type": "MultiPolygon", "coordinates": [[ring]]}}
    lejos = {**grande, "id": 2, "area_ha": 50000, "bbox": [-4.0, 40.0, -3.9, 40.1]}

    class R:
        def __init__(self, d): self.d = d
        def raise_for_status(self): pass
        def json(self): return {"results": self.d, "next": None}

    class Ses:
        def get(self, url, params=None, timeout=None): return R([grande, lejos])

    f, otros = effis.buscar("2026-07-25", 39.82, -0.23, Ses())   # punto 0,01° fuera de la caja
    assert f["id"] == 1 and [o["id"] for o in otros] == [2]
    effis.figura(f, tmp_path / "p.png", 39.82, -0.23)
    assert (tmp_path / "p.png").stat().st_size > 1000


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


def test_presentacion_basica(tmp_path: Path):
    """Figuras sencillas + deck básico con datos sintéticos (sin red ni CDS)."""
    from aemet_informe import figuras_basicas

    sinteticos.sinoptico(tmp_path)
    sinteticos.foehn(tmp_path)
    assert mapas_sinopticos.main(["--fecha", "2026-07-25", "--dir", str(tmp_path), "--horas", "12"]) == 0
    assert corte_foehn.main(["--fecha", "2026-07-25", "--dir", str(tmp_path), "--horas", "12"]) == 0
    assert figuras_basicas.main(["--fecha", "2026-07-25", "--dir", str(tmp_path)]) == 0
    for n in ("mediodia", "viento_oeste", "foehn_esquema"):
        assert (tmp_path / "basico" / f"{n}.png").stat().st_size > 1000

    import yaml

    raiz = Path(__file__).resolve().parents[1]
    diap = yaml.safe_load((raiz / "informe/diapositivas_basico.yml").read_text(encoding="utf-8"))
    ids = {f["id"] for f in yaml.safe_load((raiz / "refs/fuentes.yml").read_text(encoding="utf-8"))["fuentes"]}
    assert {i for d in diap["diapositivas"] for i in d.get("fuentes", [])} <= ids
    assert (raiz / diap["portada_imagen"].lstrip("@")).is_file()
