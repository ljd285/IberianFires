"""Comprueba DOIs (Crossref) y URLs de fuentes.yml. Sale con 1 si alguno falla.

- DOI: consulta Crossref y compara el título del registro con el de fuentes.yml (difflib >= 0,75);
  así se detecta un DOI que existe pero es de otro artículo.
- URL: solo que responda (< 400).
- Sin doi ni url: se listan como PENDIENTE (no hacen fallar).
"""
import difflib
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

UMBRAL = 0.75


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"<[^>]+>", "", t or "").lower()).strip()


def parecido(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def _get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "iberianfires-refs-check"})
    return urllib.request.urlopen(req, timeout=20)


def comprobar(f: dict) -> str:
    """Devuelve '' si está bien o el motivo del fallo."""
    try:
        if f.get("doi"):
            datos = json.load(_get("https://api.crossref.org/works/" + urllib.parse.quote(f["doi"], safe="")))
            titulo = " ".join(datos["message"].get("title", [""]))
            r = parecido(titulo, f["titulo"])
            return "" if r >= UMBRAL else f"el DOI es de otro título ({r:.2f}): {titulo!r}"
        return "" if _get(f["url"]).status < 400 else "no responde"
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
        return f"error: {e}"


def main() -> int:
    fuentes = yaml.safe_load((Path(__file__).parent / "fuentes.yml").read_text(encoding="utf-8"))["fuentes"]
    fallos = 0
    for f in fuentes:
        if not (f.get("doi") or f.get("url")):
            print(f"PENDIENTE {f['id']}: sin doi ni url")
            continue
        motivo = comprobar(f)
        fallos += bool(motivo)
        print(f"{'FALLA    ' if motivo else 'OK       '}{f['id']}{': ' + motivo if motivo else ''}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
