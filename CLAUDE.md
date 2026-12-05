# Iberian Fires

Casos de estudio meteorológicos de incendios forestales en la península ibérica, con foco en el papel del poniente (vientos del oeste). Primer evento: incendio de la Vall d'Uixó (Castellón), iniciado el 25/07/2026, controlado el 04/08, extinguido el 02/09, 9.599 ha.

Objetivo final: una presentación con cuatro escalas:
1. **Sinóptica**: contrastar la hipótesis del poniente con ERA5 (MSLP, 850 y 500 hPa). *Hecho* (`mapas_sinopticos`).
2. **Superficie**: entrada del poniente y giro a brisa hora a hora, de Segorbe (barlovento) a Vall d'Uixó (sotavento). *Pendiente* (SiAR).
3. **Vertical**: perfiles ERA5 frente a pseudosondeos de AEMET (10 °C/km el 25/07, inversiones el 29/07). *Parcial*: corte Föhn hecho; faltan los perfiles.
4. **Contexto**: posición del 25/07 en la serie de días de poniente desde 1999. *Pendiente*.

## Estructura real

```
events/<id>.yaml        # UN fichero por incendio: fuente única de fechas, punto, dominios, estaciones
aemet_informe/          # paquete actual: config.py (carga events/), era5_evento, mapas_sinopticos, corte_foehn
informe/                # diapositivas.yml + generar_pptx.py
refs/                   # fuentes.yml + comprobar.py (todas verificada: false)
tests/                  # pytest con NetCDF sintéticos
eventos/<fecha>/        # SALIDA (en .gitignore): NetCDF, CSV, PNG
```

Migración prevista a `src/iberian_fires/{sources,analysis,plots}` cuando entre SiAR; hasta entonces, código nuevo en `aemet_informe/` (o `sources/` dentro de él). No confundir `events/` (configuración, en git) con `eventos/` (salidas, fuera de git).

## Cómo añadir un incendio
Copiar `events/vall_duixo_2026.yaml`, cambiar los datos y lanzar con `--evento <id>`. Nada del evento debe quedar fijado en el código: `config.cargar_evento()` lo lee todo del YAML. `null` = pendiente de verificar; no inventar códigos ni coordenadas.

## Convenciones

- **Todo en UTC.** SiAR/IVIA trabaja en hora solar: convertir al descargar, documentar la conversión y comprobarla con un test (p. ej. máximo de radiación). No asumir un desfase fijo sin confirmarlo en la documentación del API.
- **Unidades SI comunes.** La API de SiAR puede devolver el viento en km/h o m/s: comprobarlo.
- **Viento a 10 m.** Las estaciones SiAR suelen medir a 2 m (verificar en ficha técnica). Para el FWI, corregir con perfil logarítmico con rugosidad `z0` explícita en el YAML.
- **Esquema común tras normalizar:** `ts_utc, T_C, HR_pct, V_ms, dir_deg, ...`.
- **Credenciales solo en `.env`** (ya en `.gitignore`): `SIAR_NIF`, `SIAR_PASSWORD`, `AEMET_API_KEY`. La clave del CDS va en `~/.cdsapirc` (en CI, secreto `CDSAPI_KEY`). Nunca en código ni en logs.
- Tests: `pytest -q` (sin red ni CDS; datos sintéticos y, para SiAR/AEMET, respuestas JSON fijas).

## Fuentes

### SiAR (API nacional del MAPA, incluye la red IVIA)
- Base: `https://servicio.mapa.gob.es/siarapi`. Devuelve JSON.
- Token en tres pasos:
  1. `GET /API/V1/Autenticacion/cifrarCadena?cadena={NIF}`
  2. Lo mismo con la contraseña.
  3. `GET /API/V1/Autenticacion/obtenerToken?Usuario={nif_cifrado}&Password={pass_cifrada}`
- Estaciones: `GET /API/V1/Info/ESTACIONES?token=...`. Filtrar Castellón para obtener los `Codigo` y rellenarlos en el YAML del evento.
- Datos: `GET /API/V1/Datos/{Horarios|Diarios|Semanales|Mensuales}/{CCAA|PROVINCIA|ESTACION}?token=...&Id=X&Id=Y&FechaInicial=YYYY-MM-DD&FechaFinal=YYYY-MM-DD`
  - Los horarios no traen racha. Los diarios traen `VelVientoMax` con su hora (`HorMinVelMax`) y dirección.
  - `DatosCalculados=true` añade ETo (Penman-Monteith) en diarios.
- Límites por token: `/Info/ACCESOS` (el manual da 30 peticiones/min y 1.000/día).
- Datos no oficiales ni completamente validados: filtrar con `/Info/CODIGOSVALIDACION`.
- IVIA Vall d'Uixó: 105 m (UTM 30N 737127/4408770), ~3 km al sur del casco, en regadío. Datos desde 1999.

### AEMET OpenData
- Almassora 8500A (43 m, con viento) y Sagunto 8446Y (24 m, semiautomática; comprobar variables).
- Diarios: `/api/valores/climatologicos/diarios/datos/fechaini/.../fechafin/.../estacion/{idema}`.

### ERA5 / ERA5-Land
- Niveles de presión y superficie para mapas sinópticos y corte Föhn (`era5_evento`); ERA5-Land horario en el punto de ignición (pendiente). Descarga con `cdsapi`.

## Límites conocidos

- Ninguna estación representa la sierra d'Espadà: las de SiAR están en regadío a baja cota. Las laderas solo con ERA5 o HARMONIE.
- SiAR solo cubre zonas de regadío de 12 CCAA. Portugal necesitaría IPMA aparte.
- El punto de ignición real (`ignicion` en el YAML) está sin rellenar; el punto de referencia es el casco urbano.

## Próximas tareas

1. *(Código hecho, sin probar contra la API real)* `aemet_informe/sources/siar.py`: autenticación, estaciones y descarga horaria/diaria 24/07–05/08/2026 (Vall d'Uixó, Onda, Segorbe) con códigos de validación; crudo en `data/raw/siar/`, normalizado en UTC en `data/processed/`. Tests con fixtures y de conversión horaria.
2. Panel T/HR/viento de las tres estaciones para el 25/07.
3. Climatología de poniente desde 1999, perfiles AEMET, FWI y perímetro.
4. Verificar `refs/fuentes.yml` y validar en test que los ids de `diapositivas.yml` existen.

## Estado de SiAR
El cliente y la normalización están implementados y probados con respuestas sintéticas. Pendiente con credenciales reales: (1) rellenar `codigo` de las estaciones en el YAML (`--listar-estaciones`); (2) confirmar nombres de campo (`siar.COLUMNAS`), unidad del viento y huso horario con `diagnostico_hora_radiacion`; (3) ejecutar la descarga 24/07–05/08.
