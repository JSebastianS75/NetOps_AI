# Dataset NSFNET — NetOps AI

## Descripción

Conjunto de registros históricos de telemetría obtenidos durante la
emulación de la topología NSFNET con Mininet y Open vSwitch.

Archivo publicado: `nsfnet_dataset_100815.csv`.

## Características verificadas

- Registros: 100.815.
- Columnas: 9.
- Valores nulos: 0.
- Filas duplicadas: 0.
- Tamaño aproximado: 4,7 MB.
- Formato: CSV.
- Campo temporal: `ts`, con marcas de tiempo Unix.

## Variables

| Variable | Descripción |
|---|---|
| `ts` | Marca temporal del registro. |
| `src` | Switch o extremo de origen. |
| `dst` | Switch o extremo de destino. |
| `bw` | Ancho de banda asociado al enlace. |
| `delay` | Valor de retardo registrado. |
| `tx_mbps` | Tasa de transmisión registrada. |
| `util` | Utilización registrada. |
| `tx_pkts` | Paquetes transmitidos. |
| `drops` | Paquetes descartados registrados. |

Las unidades y escalas deben interpretarse de acuerdo con el mecanismo
de recolección implementado en el proyecto.

## Uso en Machine Learning

El script `base_sdn_kdn/train_final_kdn.py` utiliza registros anteriores
para construir características temporales y predecir la utilización de
la siguiente observación dentro de una misma sesión.

Entre las características se incluyen valores de utilización anteriores,
promedios móviles, paquetes transmitidos, descartes, ancho de banda y
retardo.

El script genera los archivos candidatos:

- `model_final_candidato.joblib`
- `metrics_final_candidato.json`

Estos archivos son candidatos de entrenamiento y evaluación. El script
no debe confundirse con una actualización automática del modelo activo
utilizado por el backend.

## Limitaciones conocidas

- La columna `drops` contiene únicamente valores cero en este conjunto.
  Por tanto, este dataset no permite evaluar adecuadamente un modelo de
  predicción de descartes de paquetes.
- Los resultados de entrenamiento dependen del conjunto de datos, las
  dependencias y la configuración utilizadas.

## Integridad

SHA-256:

`3e2312794eb74c9e1ca63ef391e6be42bfde02bbe79e0e7a78694250cd86e616`
