"""Genera la presentación PPTX a partir de informe/diapositivas.yml y eventos/<fecha>/.

Uso:
    python informe/generar_pptx.py --fecha 2026-07-25 [--salida informe/salida/iberianfires.pptx]

Las figuras que no existan se sustituyen por un recuadro «pendiente de datos».
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import sys
from pathlib import Path

import yaml
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Inches, Pt

RAIZ = Path(__file__).resolve().parents[1]
NIVELES = {"oficial": "Official", "cientifica": "Scientific", "operativa": "Operational"}
AZUL, GRIS = RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x59, 0x59, 0x59)


def _texto(slide, x, y, w, h, lineas, tam, color=None, negrita=False, viñeta=False):
    tf = slide.shapes.add_textbox(x, y, w, h).text_frame
    tf.word_wrap = True
    for i, l in enumerate(lineas):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = ("• " if viñeta else "") + l
        p.font.size, p.font.bold = Pt(tam), negrita
        if color:
            p.font.color.rgb = color
        p.space_after = Pt(6)
    return tf


def _patron(pat: str, fecha: str) -> str:
    """{T0}, {T-24}, {T-48} -> AAAAMMDD del día del evento y de 1 y 2 días antes."""
    d0 = date.fromisoformat(fecha)
    for h in (0, 24, 48):
        marca = "{T0}" if h == 0 else f"{{T-{h}}}"
        pat = pat.replace(marca, (d0 - timedelta(hours=h)).strftime("%Y%m%d"))
    return pat


def _figuras(carpeta: Path, patrones, fecha: str) -> list[Path]:
    out = []
    for pat in patrones or []:
        out += sorted(carpeta.glob(_patron(pat, fecha)))[:1]
    return out


def _corto(r: dict) -> str:
    """Cita corta: campo `corto`, o primer apellido (+ et al.) y año."""
    if r.get("corto"):
        return r["corto"]
    autor = r["autor"]
    if "," in autor or "et al" in autor:
        autor = autor.split(",")[0].replace(" et al.", "").strip() + " et al."
    return f"{autor}, {r['año']}" if r.get("año") else autor


def _estado(r: dict) -> str:
    return {True: "", "parcial": " [PARTLY VERIFIED]"}.get(r.get("verificada"), " [NOT VERIFIED]")


def _pie(fuentes, refs) -> str:
    nombres = [_corto(refs[i]) if i in refs else f"[{i}?]" for i in fuentes]
    return "Sources: " + "; ".join(nombres) if nombres else ""


def construir(fecha: str, salida: Path) -> None:
    contenido = yaml.safe_load((RAIZ / "informe/diapositivas.yml").read_text(encoding="utf-8"))
    fuentes = yaml.safe_load((RAIZ / "refs/fuentes.yml").read_text(encoding="utf-8"))["fuentes"]
    refs = {f["id"]: f for f in fuentes}
    evento = RAIZ / "eventos" / fecha

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    vacia = prs.slide_layouts[6]
    W, H = prs.slide_width, prs.slide_height

    s = prs.slides.add_slide(vacia)  # portada
    _texto(s, Inches(0.8), Inches(2.4), W - Inches(1.6), Inches(1.5), [contenido["titulo"]], 36, AZUL, True)
    _texto(s, Inches(0.8), Inches(4.2), W - Inches(1.6), Inches(1), [contenido["subtitulo"]], 20, GRIS)

    for d in contenido["diapositivas"]:
        s = prs.slides.add_slide(vacia)
        _texto(s, Inches(0.5), Inches(0.3), W - Inches(1), Inches(1), [d["titulo"]], 28, AZUL, True)
        quiere_fig = bool(d.get("figura"))
        fila = d.get("disposicion") == "fila"  # figuras en horizontal bajo el texto
        if quiere_fig and fila:
            _texto(s, Inches(0.5), Inches(1.2), W - Inches(1), Inches(1.2), d["puntos"], 16, viñeta=True)
        else:
            ancho_txt = Inches(4.6) if quiere_fig else W - Inches(1)
            _texto(s, Inches(0.5), Inches(1.4), ancho_txt, Inches(5), d["puntos"], 18 if quiere_fig else 22, viñeta=True)
        if quiere_fig:
            n = len(d["figura"])
            if fila:
                y_fig = max(2.5, 1.3 + 0.38 * len(d["puntos"]))  # más viñetas -> figuras más abajo, sin pisar el texto
                x_ini, y_ini, ancho_tot, alto_tot = Inches(0.4), Inches(y_fig), W - Inches(0.8), Inches(6.6 - y_fig)
            else:
                x_ini, y_ini, ancho_tot, alto_tot = Inches(5.3), Inches(1.4), W - Inches(5.8), Inches(5.2)
            for k, patron in enumerate(d["figura"]):
                if fila:
                    x, y, ancho, alto = x_ini + ancho_tot / n * k, y_ini, ancho_tot / n - Inches(0.1), alto_tot
                else:
                    alto = alto_tot / n
                    x, y, ancho = x_ini, y_ini + alto * k, ancho_tot
                f = _figuras(evento, [patron], fecha)
                if f:
                    pic = s.shapes.add_picture(str(f[0]), x, y)
                    r = min(ancho / pic.width, (alto - Inches(0.1)) / pic.height)
                    pic.width, pic.height = Emu(int(pic.width * r)), Emu(int(pic.height * r))
                else:
                    _texto(s, x, y, ancho, alto, [f"[figure not available: {patron}]"], 14, GRIS)
        pie = _pie(d.get("fuentes", []), refs)
        if pie:
            _texto(s, Inches(0.5), H - Inches(0.8), W - Inches(1), Inches(0.6), [pie], 11, GRIS)
        s.notes_slide.notes_text_frame.text = "\n".join(
            ([d["notas"]] if d.get("notas") else []) + [
            f"- {refs[i]['titulo']} ({NIVELES.get(refs[i]['nivel'])})"
            f"{_estado(refs[i])}"
            for i in d.get("fuentes", []) if i in refs])

    s = prs.slides.add_slide(vacia)  # fuentes, de oficial a operativa
    _texto(s, Inches(0.5), Inches(0.3), W - Inches(1), Inches(1), ["Sources"], 28, AZUL, True)
    orden = list(NIVELES)
    lineas = [f"[{NIVELES[r['nivel']]}] {_corto(r)} — {r['titulo']}{_estado(r)}"
              for r in sorted(fuentes, key=lambda r: (orden.index(r["nivel"]), -r.get("prioridad", 0)))]
    _texto(s, Inches(0.5), Inches(1.3), W - Inches(1), Inches(5.8), lineas, 11)

    salida.parent.mkdir(parents=True, exist_ok=True)
    prs.save(salida)
    print(f"[pptx] {salida} ({len(prs.slides)} diapositivas)")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--evento", default="vall_duixo_2026", help="id de events/<id>.yaml")
    p.add_argument("--fecha", help="def. poniente_dia del evento")
    p.add_argument("--salida", default=str(RAIZ / "informe/salida/iberianfires.pptx"))
    a = p.parse_args()
    sys.path.insert(0, str(RAIZ))
    from aemet_informe import config
    construir(a.fecha or config.cargar_evento(a.evento).poniente_dia, Path(a.salida))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
