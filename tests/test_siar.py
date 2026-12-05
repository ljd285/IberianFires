"""SiAR sin red: sesión falsa y datos SINTÉTICOS.
Los nombres de campo del JSON son los supuestos de siar.COLUMNAS, no una respuesta real."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from aemet_informe.sources import siar


class Resp:
    def __init__(self, texto="", datos=None, status=200):
        self.text, self._d, self.status_code = texto, datos, status

    def json(self):
        return self._d


class Sesion:
    def __init__(self, datos=None):
        self.llamadas, self.datos = [], datos

    def get(self, url, params=None, timeout=None):
        self.llamadas.append((url, params))
        if url.endswith("cifrarCadena"):
            return Resp('"cif_' + params["cadena"] + '"')
        if url.endswith("obtenerToken"):
            return Resp('"TOK"')
        return Resp(datos=self.datos)


def cliente(datos=None):
    s = Sesion(datos)
    return siar.SiarClient("NIF", "PW", sesion=s, pausa=0), s


def test_token_en_tres_pasos_y_se_reutiliza():
    c, s = cliente([{"x": 1}])
    c.estaciones()
    c.accesos()
    urls = [u.rsplit("/", 1)[1] for u, _ in s.llamadas]
    assert urls == ["cifrarCadena", "cifrarCadena", "obtenerToken", "ESTACIONES", "ACCESOS"]
    tok = dict(s.llamadas[2][1])
    assert tok == {"Usuario": "cif_NIF", "Password": "cif_PW"}
    assert ("token", "TOK") in s.llamadas[3][1]


def test_datos_repite_id_y_fechas():
    c, s = cliente([])
    c.datos("Horarios", ["A1", "B2"], date(2026, 7, 24), date(2026, 8, 5))
    url, p = s.llamadas[-1]
    assert url.endswith("/API/V1/Datos/Horarios/ESTACION")
    assert [v for k, v in p if k == "Id"] == ["A1", "B2"]
    assert ("FechaInicial", "2026-07-24") in p and ("FechaFinal", "2026-08-05") in p


def test_error_http_no_filtra_token():
    class Mala(Sesion):
        def get(self, url, params=None, timeout=None):
            return Resp(status=500) if "Datos" in url else super().get(url, params, timeout)
    c = siar.SiarClient("NIF", "PW", sesion=Mala(), pausa=0)
    with pytest.raises(siar.SiarError) as e:
        c.datos("Horarios", ["A"], date(2026, 7, 24), date(2026, 7, 25))
    assert "TOK" not in str(e.value) and "PW" not in str(e.value)


def test_filtrar_estaciones_sin_acentos():
    est = [{"Codigo": "V01", "Estacion": "La Vall d'Uixó", "Provincia": "Castellón"},
           {"Codigo": "X", "Estacion": "Otra", "Provincia": "Valencia"}]
    assert [e["Codigo"] for e in siar.filtrar_estaciones(est, "castellon")] == ["V01"]


def _horarios(desplazamiento_h=0, lon=-0.23):
    """Dos días de radiación en forma de campana centrada en el mediodía solar (UTC) + desfase."""
    filas = []
    for dia in ("2026-07-25", "2026-07-26"):
        for h in range(24):
            hs = h - desplazamiento_h               # hora tal como la reporta la estación
            if not 0 <= hs < 24:
                continue
            rad = max(0.0, np.cos((h - (12 - lon / 15)) / 7 * np.pi / 2)) * 900
            filas.append({"Fecha": dia, "HoraMin": f"{hs:02d}00", "Estacion": "E1",
                          "TempMedia": 25.0, "HumedadMedia": 40, "VelViento": 36.0,
                          "DirViento": 270, "Radiacion": rad, "CodValidacion": "OK"})
    return filas


def test_normaliza_utc_viento_y_conserva_columnas():
    df = siar.normalizar_horarios(_horarios(), "kmh", 0)
    assert list(df.columns[:2]) == ["ts_utc", "estacion"]
    assert df["V_ms"].iloc[0] == pytest.approx(10.0)       # 36 km/h
    assert "CodValidacion" in df.columns
    d2 = siar.normalizar_horarios(_horarios(), "ms", 2)
    assert (d2["ts_utc"] - df["ts_utc"]).eq(pd.Timedelta(hours=2)).all()


def test_unidad_viento_obligatoria_y_columna_ausente():
    with pytest.raises(ValueError):
        siar.normalizar_horarios(_horarios(), "mph", 0)
    with pytest.raises(siar.SiarError):
        siar.normalizar_horarios([{"Fecha": "2026-07-25", "X": 1}], "ms", 0)


@pytest.mark.parametrize("desfase", [0, 1, 2, -1])
def test_diagnostico_recupera_el_desfase(desfase):
    # hora reportada = UTC - desfase  ->  hay que SUMAR `desfase` para volver a UTC
    df = siar.normalizar_horarios(_horarios(desplazamiento_h=desfase), "ms", 0)
    r = siar.diagnostico_hora_radiacion(df, lon=-0.23)
    assert r["offset_sugerido_h"] == desfase


@pytest.mark.parametrize("h,esperado", [("0000", 0), (600, 6), ("06:00", 6), ("2300", 23), ("7", 7)])
def test_hora_a_timedelta(h, esperado):
    assert siar._hora_a_timedelta(h) == pd.Timedelta(hours=esperado)


def test_evento_sin_codigos_siar_da_error_claro():
    from aemet_informe import config
    with pytest.raises(SystemExit, match="codigo"):
        siar._estaciones_evento(config.cargar_evento(), ["vall_duixo"])
