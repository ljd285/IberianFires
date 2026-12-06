"""Cliente de la API SiAR (MAPA, incluye la red IVIA): autenticación, estaciones y datos.

Uso (necesita SIAR_NIF y SIAR_PASSWORD en .env o en el entorno):
    python -m aemet_informe.sources.siar --listar-estaciones --provincia Castell
    python -m aemet_informe.sources.siar --evento vall_duixo_2026 \\
        --unidad-viento ms --offset-utc-h 0

AVISO: los nombres de campo del JSON (COLUMNAS) y el huso horario de los datos NO están
confirmados con una respuesta real. Antes de fiarse de las series:
  1. Revisar data/raw/siar/*.json frente a COLUMNAS.
  2. Pasar `diagnostico_hora_radiacion` a los datos y fijar --offset-utc-h con su resultado.
Nunca se escriben el NIF, la contraseña ni el token en logs, ficheros ni mensajes de error.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aemet_informe import config  # noqa: E402

BASE = "https://servicio.mapa.gob.es/siarapi"
RAW_DIR = config.RAIZ / "data" / "raw" / "siar"
PROCESSED_DIR = config.RAIZ / "data" / "processed"

# Nombre canónico -> posibles nombres en el JSON de SiAR (sin distinguir mayúsculas).
# A CONFIRMAR con una respuesta real.
COLUMNAS = {
    "fecha": ("Fecha",),
    "hora": ("HoraMin", "HorMin", "Hora"),
    "estacion": ("Estacion", "Codigo", "IdEstacion"),
    "T_C": ("TempMedia", "Temperatura"),
    "HR_pct": ("HumedadMedia", "HumedadRelativa"),
    "V": ("VelViento", "VelVientoMedia"),
    "dir_deg": ("DirViento", "DirVientoMedia"),
    "rad": ("Radiacion",),
    "precip_mm": ("Precipitacion",),
}
KMH_A_MS = 1 / 3.6


# ----------------------------------------------------------------- entorno --
def cargar_env(ruta: Path | None = None) -> None:
    """Lee un .env mínimo (CLAVE=valor) sin pisar variables ya definidas."""
    ruta = ruta or config.RAIZ / ".env"
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, v = linea.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


class SiarError(RuntimeError):
    pass


# ------------------------------------------------------------------ cliente --
class SiarClient:
    def __init__(self, nif: str, password: str, sesion: requests.Session | None = None,
                 base: str = BASE, pausa: float = 2.0, timeout: float = 60.0):
        self._nif, self._password = nif, password
        self.s = sesion or requests.Session()
        self.base, self.pausa, self.timeout = base.rstrip("/"), pausa, timeout
        self._token: str | None = None
        self._ultima = 0.0

    @classmethod
    def desde_env(cls, **kw) -> "SiarClient":
        cargar_env()
        nif, pw = os.environ.get("SIAR_NIF"), os.environ.get("SIAR_PASSWORD")
        if not nif or not pw:
            raise SiarError("Faltan SIAR_NIF y/o SIAR_PASSWORD (en .env o en el entorno).")
        return cls(nif, pw, **kw)

    def _get(self, ruta: str, params) -> requests.Response:
        # ~30 peticiones/min según el manual: se espacian.
        espera = self.pausa - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        try:
            r = self.s.get(f"{self.base}{ruta}", params=params, timeout=self.timeout)
        except requests.RequestException as e:  # su texto puede incluir la URL con el token
            raise SiarError(f"Fallo de red en {ruta}: {type(e).__name__}") from None
        finally:
            self._ultima = time.monotonic()
        if r.status_code != 200:
            raise SiarError(f"{ruta}: HTTP {r.status_code}")
        return r

    def _cifrar(self, cadena: str) -> str:
        r = self._get("/API/V1/Autenticacion/cifrarCadena", {"cadena": cadena})
        return r.text.strip().strip('"')

    @property
    def token(self) -> str:
        if self._token is None:
            r = self._get("/API/V1/Autenticacion/obtenerToken",
                          {"Usuario": self._cifrar(self._nif),
                           "Password": self._cifrar(self._password)})
            self._token = r.text.strip().strip('"')
            if not self._token:
                raise SiarError("obtenerToken devolvió una respuesta vacía.")
        return self._token

    def json(self, ruta: str, **params):
        p = [("token", self.token)]
        for k, v in params.items():
            p += [(k, x) for x in (v if isinstance(v, (list, tuple)) else [v])]
        return self._get(ruta, p).json()

    def estaciones(self) -> list[dict]:
        return self.json("/API/V1/Info/ESTACIONES")

    def codigos_validacion(self) -> list[dict]:
        return self.json("/API/V1/Info/CODIGOSVALIDACION")

    def accesos(self):
        return self.json("/API/V1/Info/ACCESOS")

    def datos(self, tipo: str, ids: list[str], ini: date, fin: date,
              calculados: bool = False):
        if tipo not in ("Horarios", "Diarios", "Semanales", "Mensuales"):
            raise ValueError(tipo)
        extra = {"DatosCalculados": "true"} if calculados else {}
        return self.json(f"/API/V1/Datos/{tipo}/ESTACION", Id=[str(i) for i in ids],
                         FechaInicial=ini.isoformat(), FechaFinal=fin.isoformat(), **extra)


# ---------------------------------------------------------------- utilidades --
def _sin_acentos(t) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(t))
                   if unicodedata.category(c) != "Mn").lower()


def filtrar_estaciones(estaciones: list[dict], texto: str) -> list[dict]:
    """Estaciones cuyo JSON contiene `texto` (sin acentos ni mayúsculas) en algún valor."""
    t = _sin_acentos(texto)
    return [e for e in estaciones if any(t in _sin_acentos(v) for v in e.values())]


def _columna(df: pd.DataFrame, candidatos: tuple[str, ...]) -> str | None:
    bajas = {c.lower(): c for c in df.columns}
    for c in candidatos:
        if c.lower() in bajas:
            return bajas[c.lower()]
    return None


def _hora_a_timedelta(h) -> pd.Timedelta:
    """'0000', 600, '06:00' o '6' -> Timedelta."""
    s = str(h).strip().replace(":", "")
    if not s.isdigit():
        raise ValueError(f"Hora no interpretable: {h!r}")
    n = int(s)
    if len(s) <= 2 and n < 24:
        return pd.Timedelta(hours=n)
    return pd.Timedelta(hours=n // 100, minutes=n % 100)


def normalizar_horarios(datos: list[dict], unidad_viento: str, offset_utc_h: float) -> pd.DataFrame:
    """JSON horario de SiAR -> DataFrame en UTC con el esquema común.

    unidad_viento: 'ms' o 'kmh' (obligatoria: comprobarla en la respuesta real).
    offset_utc_h: horas que hay que SUMAR a la hora del dato para obtener UTC
        (0 si ya viene en UTC). Se obtiene con `diagnostico_hora_radiacion`.
    Las columnas no reconocidas se conservan tal cual (incluidos códigos de validación).
    """
    if unidad_viento not in ("ms", "kmh"):
        raise ValueError("unidad_viento debe ser 'ms' o 'kmh'")
    df = pd.DataFrame(datos)
    if df.empty:
        return df
    usadas, out = set(), {}
    for canon, cand in COLUMNAS.items():
        col = _columna(df, cand)
        if col:
            out[canon] = df[col]
            usadas.add(col)
    for oblig in ("fecha", "hora"):
        if oblig not in out:
            raise SiarError(f"No encuentro la columna de {oblig} (candidatas {COLUMNAS[oblig]}); "
                            f"columnas recibidas: {list(df.columns)}")
    res = pd.DataFrame(out)
    local = pd.to_datetime(res.pop("fecha")) + res.pop("hora").map(_hora_a_timedelta)
    res.insert(0, "ts_utc", local + pd.Timedelta(hours=offset_utc_h))
    for c in ("T_C", "HR_pct", "V", "dir_deg", "rad", "precip_mm"):
        if c in res:
            res[c] = pd.to_numeric(res[c], errors="coerce")
    if "V" in res:
        res["V_ms"] = res.pop("V") * (KMH_A_MS if unidad_viento == "kmh" else 1.0)
    otras = df[[c for c in df.columns if c not in usadas]]
    claves = [c for c in ("estacion", "ts_utc") if c in res.columns]
    return pd.concat([res, otras], axis=1).sort_values(claves).reset_index(drop=True)


def diagnostico_hora_radiacion(df: pd.DataFrame, lon: float) -> dict:
    """Estima el desfase del huso comparando la hora del máximo de radiación con el mediodía solar.

    `df` debe haberse normalizado con offset_utc_h=0 (hora tal como viene).
    Devuelve hora media del máximo, mediodía solar en UTC y el offset sugerido, redondeado a
    0,5 h (se ignora la ecuación del tiempo, ±15 min).
    """
    d = df.dropna(subset=["rad"]).copy()
    d["dia"] = d["ts_utc"].dt.date
    claves = ["estacion", "dia"] if "estacion" in d else ["dia"]
    horas = []
    for _, g in d.groupby(claves):
        if g["rad"].max() > 0:
            t = g.loc[g["rad"].idxmax(), "ts_utc"]
            horas.append(t.hour + t.minute / 60)
    if not horas:
        raise SiarError("Sin radiación para el diagnóstico.")
    h = float(np.mean(horas))
    noon = 12.0 - lon / 15.0
    return {"hora_max_media": h, "mediodia_solar_utc": noon,
            "offset_sugerido_h": round((noon - h) * 2) / 2}


def guardar_crudo(datos, tipo: str, estacion_ids: list[str], ini: date, fin: date,
                  directorio: Path = RAW_DIR) -> Path:
    directorio.mkdir(parents=True, exist_ok=True)
    nombre = f"{tipo.lower()}_{'-'.join(map(str, estacion_ids))}_{ini}_{fin}.json"
    ruta = directorio / re.sub(r"[^\w.\-]", "_", nombre)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    return ruta


# ----------------------------------------------------------------------- CLI --
def _estaciones_evento(ev: config.Evento, ids: list[str] | None) -> dict[str, dict]:
    sel = {e["id"]: e for e in ev.estaciones.get("siar", []) if not ids or e["id"] in ids}
    sin = [k for k, e in sel.items() if not e.get("codigo")]
    if sin:
        raise SystemExit(f"Sin `codigo` SiAR en events/{ev.id}.yaml para: {', '.join(sin)}. "
                         "Obténlos con --listar-estaciones y rellénalos.")
    return sel


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--evento", default=config.EVENTO_DEFECTO)
    p.add_argument("--listar-estaciones", action="store_true")
    p.add_argument("--provincia", default="Castell", help="texto a buscar al listar")
    p.add_argument("--estaciones", nargs="*", default=["vall_duixo", "segorbe", "onda"],
                   help="ids del YAML (def. vall_duixo segorbe onda)")
    p.add_argument("--desde", help="AAAA-MM-DD (def. inicio - 1 día)")
    p.add_argument("--hasta", help="AAAA-MM-DD (def. controlado + 1 día)")
    p.add_argument("--unidad-viento", choices=["ms", "kmh"])
    p.add_argument("--offset-utc-h", type=float, help="horas a sumar a la hora del dato para UTC")
    a = p.parse_args(argv)

    cli = SiarClient.desde_env()
    if a.listar_estaciones:
        for e in filtrar_estaciones(cli.estaciones(), a.provincia):
            print(json.dumps(e, ensure_ascii=False))
        return 0

    if a.unidad_viento is None or a.offset_utc_h is None:
        p.error("indica --unidad-viento y --offset-utc-h (compruébalos con una respuesta real; "
                "ver el aviso del docstring)")
    ev = config.cargar_evento(a.evento)
    sel = _estaciones_evento(ev, a.estaciones)
    ini = date.fromisoformat(a.desde) if a.desde else \
        date.fromisoformat(ev.fechas["inicio"]) - timedelta(days=1)
    fin = date.fromisoformat(a.hasta) if a.hasta else \
        date.fromisoformat(ev.fechas["controlado"]) + timedelta(days=1)
    codigos = [e["codigo"] for e in sel.values()]

    for tipo in ("Horarios", "Diarios"):
        datos = cli.datos(tipo, codigos, ini, fin)
        print(f"[siar] crudo: {guardar_crudo(datos, tipo, codigos, ini, fin)}")
        if tipo == "Horarios":
            df = normalizar_horarios(datos, a.unidad_viento, a.offset_utc_h)
            PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
            out = PROCESSED_DIR / f"siar_horarios_{ev.id}.csv"
            df.to_csv(out, index=False)
            print(f"[siar] normalizado (UTC): {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
