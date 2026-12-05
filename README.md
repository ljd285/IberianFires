# IberianFires

Vientos del oeste e incendios forestales en la península ibérica: pipeline reproducible
por evento que descarga ERA5, genera figuras y monta la presentación PPTX.

## Flujo
```
pip install -r requirements.txt          # y credenciales CDS en ~/.cdsapirc
python -m aemet_informe.era5_evento --fecha 2026-07-25 --sinoptico --foehn
python -m aemet_informe.mapas_sinopticos --fecha 2026-07-25 [--horas 12]
python -m aemet_informe.corte_foehn --fecha 2026-07-25 [--horas 12]
python informe/generar_pptx.py --fecha 2026-07-25
```

Salida en `eventos/<fecha>/`: `mapas/sinoptico_*.png`, `cortes/foehn_*.png`,
`serie_punto.csv`, `serie_superficie.csv`. La presentación queda en `informe/salida/iberianfires.pptx`.
Opciones útiles: `--dias-previos N` (era5_evento), `--dir` para otra carpeta, `--lat/--lon`.
`cartopy` es opcional (costas y fronteras).

## Eventos
Cada incendio se define en `events/<id>.yaml` (fechas, punto, dominios ERA5, estaciones). Los scripts aceptan
`--evento <id>` (def. `vall_duixo_2026`) y usan su `poniente_dia` si se omite `--fecha`.
Ver `CLAUDE.md` para convenciones y tareas pendientes.

## Contenido
- `aemet_informe/` — descarga ERA5, mapas sinópticos y corte vertical Föhn (θ, |V|, orografía, T2m/HR/V10).
- `informe/diapositivas.yml` — texto y figuras de cada diapositiva (editable); `generar_pptx.py` lo convierte en PPTX.
- `refs/fuentes.yml` — fuentes ordenadas oficial → científica → operativa, con las diapositivas que apoyan.
  **Todas están `verificada: false`** hasta comprobar título/DOI/enlace; `refs/comprobar.py` los chequea.
- `tests/` — humo con datos sintéticos (`pytest -q`).

## GitHub Actions
- `evento.yml` (manual): ERA5 → figuras → PPTX como artefacto. Requiere el secreto `CDSAPI_KEY`.
- `refs.yml` (semanal): comprueba DOIs/URLs de `refs/fuentes.yml`.
- `ci.yml`: tests.
