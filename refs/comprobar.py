"""Comprueba DOIs (Crossref) y URLs de fuentes.yml. Sale con 1 si alguno falla.
Las fuentes sin doi/url se listan como pendientes (no hacen fallar)."""
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

fuentes = yaml.safe_load((Path(__file__).parent / "fuentes.yml").read_text(encoding="utf-8"))["fuentes"]
fallos = 0


def ok(url: str) -> bool:
    req = urllib.request.Request(url, headers={"User-Agent": "iberianfires-refs-check"})
    try:
        return urllib.request.urlopen(req, timeout=20).status < 400
    except (urllib.error.URLError, TimeoutError):
        return False


for f in fuentes:
    if f.get("doi"):
        url = "https://api.crossref.org/works/" + urllib.parse.quote(f["doi"], safe="")
    elif f.get("url"):
        url = f["url"]
    else:
        print(f"PENDIENTE {f['id']}: sin doi ni url")
        continue
    bien = ok(url)
    fallos += not bien
    print(("OK       " if bien else "FALLA    ") + f["id"])
sys.exit(1 if fallos else 0)
