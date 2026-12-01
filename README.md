# IberianFires

Flujo para el bloque sinóptico del informe:

```
pip install -r requirements.txt          # y credenciales CDS en ~/.cdsapirc
python -m aemet_informe.era5_evento --fecha 2026-07-25 --sinoptico
python -m aemet_informe.mapas_sinopticos --fecha 2026-07-25 [--horas 12]
```

Salida en `eventos/<fecha>/`: `mapas/sinoptico_AAAAMMDD_HHZ.png` y `serie_punto.csv`.
Opciones útiles: `--dias-previos N` (era5_evento), `--dir` para otra carpeta, `--lat/--lon` (mapas).
`cartopy` es opcional (costas y fronteras).
