# IberianFires

Vientos del oeste e incendios forestales en la península ibérica: pipeline reproducible
por evento que descarga ERA5, genera figuras y monta la presentación PPTX.

## Flujo
```
pip install -r requirements.txt
python -m aemet_informe.era5_evento --fecha 2026-07-25 --sinoptico --foehn   # ARCO-ERA5, sin cola
# alternativa: --fuente cds (necesita credenciales CDS en ~/.cdsapirc y puede tener colas de horas)
python -m aemet_informe.mapas_sinopticos --fecha 2026-07-25 [--horas 12]
python -m aemet_informe.corte_foehn --fecha 2026-07-25 [--horas 12]
python informe/generar_pptx.py --fecha 2026-07-25
```

Salida en `eventos/<fecha>/`: `mapas/sinoptico_*.png`, `cortes/foehn_*.png`,
`serie_punto.csv`, `serie_superficie.csv`. La presentación queda en `informe/salida/iberianfires.pptx`.
Opciones útiles: `--dias-previos N` (era5_evento), `--dir` para otra carpeta, `--lat/--lon`.
`cartopy` es opcional (costas y fronteras). Las figuras salen en inglés; `--lang es` las saca en español.
El texto de las diapositivas está en `informe/diapositivas.yml` (inglés).

## Eventos
Cada incendio se define en `events/<id>.yaml` (fechas, punto, dominios ERA5, estaciones). Los scripts aceptan
`--evento <id>` (def. `vall_duixo_2026`) y usan su `poniente_dia` si se omite `--fecha`.
Ver `CLAUDE.md` para convenciones y tareas pendientes.

## Contenido
- `aemet_informe/` — descarga ERA5 (`era5_arco.py`: copia pública de Google, por defecto; `era5_evento.py --fuente cds`: Copernicus CDS), mapas sinópticos y corte vertical Föhn (θ, |V|, orografía, T2m/HR/V10).
- `informe/diapositivas.yml` — texto y figuras de cada diapositiva (editable); `generar_pptx.py` lo convierte en PPTX.
- `refs/fuentes.yml` — fuentes ordenadas oficial → científica → operativa, con las diapositivas que apoyan.
  **Todas están `verificada: false`** hasta comprobar título/DOI/enlace; `refs/comprobar.py` los chequea.
- `tests/` — humo con datos sintéticos (`pytest -q`).

## GitHub Actions
- `evento.yml` (manual): ERA5 (ARCO) → figuras → PPTX como artefacto. No necesita secretos (`CDSAPI_KEY` solo para `--fuente cds`).
- `refs.yml` (semanal): comprueba DOIs/URLs de `refs/fuentes.yml`.
- `ci.yml`: tests.

## Datos
ERA5 (Copernicus/ECMWF). Por defecto se leen de ARCO-ERA5 (`gs://gcp-public-data-arco-era5`), la misma reanálisis
publicada por Google; al citar, indicar la fuente de descarga.

## Presentación básica (inglés)
Versión corta que parte de la foto del incendio (`informe/img/incendio.jpg`) y usa solo gráficas sencillas
(barras de T, HR y viento a las 12 UTC; flechas de viento a 850 hPa; esquema del Föhn):
```
python -m aemet_informe.figuras_basicas --fecha 2026-07-25
python informe/generar_pptx.py --fecha 2026-07-25 --contenido informe/diapositivas_basico.yml --salida informe/salida/iberianfires_basico.pptx
```
El texto está en `informe/diapositivas_basico.yml`. Antes de presentarla, añadir autor, fecha, hora y lugar de la foto.
