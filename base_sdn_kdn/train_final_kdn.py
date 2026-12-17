"""Entrenamiento candidato KDN con corte cronologico y sesiones temporales.
Por defecto usa el dataset versionado en datasets/ y guarda alli los candidatos.
No reemplaza el modelo activo que utiliza Flask.
"""
from pathlib import Path
import os
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error

FEATURES = [
    'util', 'util_l1', 'util_l2', 'util_l3',
    'util_ma5', 'tx_pkts', 'drops', 'bw', 'delay'
]
MAX_GAP_SECONDS = 10.0
ROOT = Path(__file__).resolve().parents[1]
DATASET = Path(os.getenv(
    'NETOPS_DATASET', str(ROOT / 'datasets' / 'nsfnet_dataset_100815.csv')
))
MODEL_OUT = Path(os.getenv(
    'NETOPS_MODEL_OUT', str(ROOT / 'datasets' / 'model_final_candidato.joblib')
))
METRICS_OUT = Path(os.getenv(
    'NETOPS_METRICS_OUT', str(ROOT / 'datasets' / 'metrics_final_candidato.json')
))


def evaluate(y, prediction):
    mse = float(mean_squared_error(y, prediction))
    return {'MSE': mse, 'RMSE': float(np.sqrt(mse)),
            'MAE': float(mean_absolute_error(y, prediction)), 'n': int(len(y))}


if not DATASET.is_file():
    raise SystemExit(f'No se encontro el dataset: {DATASET}')
df = pd.read_csv(DATASET, low_memory=False)
required = ['ts', 'src', 'dst', 'util', 'tx_pkts', 'drops', 'bw', 'delay']
missing = sorted(set(required) - set(df.columns))
if missing:
    raise SystemExit('Faltan columnas: ' + ', '.join(missing))
for col in required:
    df[col] = pd.to_numeric(df[col], errors='coerce')
raw_count = len(df)
df = (df.dropna(subset=required)
        .sort_values(['src', 'dst', 'ts'], kind='stable')
        .copy())
df['util'] = df['util'].clip(0, 1.2)

# Una sesion nueva comienza tras una interrupcion >= 10 s, o un tiempo no creciente.
delta = df.groupby(['src', 'dst'], sort=False)['ts'].diff()
new_session = delta.isna() | (delta > MAX_GAP_SECONDS) | (delta <= 0)
df['session'] = new_session.groupby([df['src'], df['dst']]).cumsum()
keys = ['src', 'dst', 'session']
g = df.groupby(keys, sort=False)['util']
for n in (1, 2, 3):
    df[f'util_l{n}'] = g.shift(n)
df['util_ma5'] = g.transform(lambda s: s.rolling(5, min_periods=1).mean())
df['target'] = g.shift(-1)
df['target_ts'] = df.groupby(keys, sort=False)['ts'].shift(-1)

# El historial requiere tres observaciones previas; el objetivo debe ser la siguiente
# observacion DE LA MISMA SESION, nunca la primera de otra campana.
df = df.dropna(subset=FEATURES + ['target', 'target_ts']).copy()
if df.empty:
    raise SystemExit('No quedaron ejemplos validos. Revisar saltos temporales.')

# Corte cronologico global. El instante objetivo de entrenamiento queda antes del corte.
cutoff = float(df['ts'].quantile(.80))
train = df.loc[df['target_ts'] <= cutoff].copy()
test = df.loc[df['ts'] > cutoff].copy()
if train.empty or test.empty:
    raise SystemExit('Entrenamiento o prueba vacios.')
Xtr, ytr = train[FEATURES], train['target']
Xte, yte = test[FEATURES], test['target']

print(f'Registros originales: {raw_count:,}')
print(f'Registros numericos validos: {int(delta.notna().sum() + delta.isna().sum()):,}')
print(f'Sesiones de enlace detectadas: {int(new_session.sum()):,}')
print(f'Muestras modelables: {len(df):,}')
print(f'Entrenamiento: {len(train):,} | Prueba: {len(test):,}')
print(f'Corte cronologico Unix: {cutoff:.3f}')
print(f'Entrenamiento max target_ts: {train.target_ts.max():.3f}')
print(f'Prueba min ts: {test.ts.min():.3f}')

lr = LinearRegression()
lr.fit(Xtr, ytr)
rf = RandomForestRegressor(n_estimators=100, max_depth=12,
                           random_state=42, n_jobs=-1)
rf.fit(Xtr, ytr)
predictions = {
    'Baseline': Xte['util'].to_numpy(),
    'Regresion lineal': lr.predict(Xte),
    'Random Forest': rf.predict(Xte)
}
results = {}
for model_name, raw_prediction in predictions.items():
    prediction = np.clip(raw_prediction, 0, 1.2)
    metrics = {'General': evaluate(yte, prediction)}
    for name, threshold in [('Con trafico', 0.0), ('Carga >= 1%', 0.01),
                            ('Carga >= 10%', 0.10)]:
        selected = yte.to_numpy() > threshold if threshold == 0 else yte.to_numpy() >= threshold
        if selected.any():
            metrics[name] = evaluate(yte.to_numpy()[selected], prediction[selected])
    results[model_name] = metrics
    print(f'\n{model_name}')
    for subset, values in metrics.items():
        print(f'  {subset}: n={values["n"]:,} MSE={values["MSE"]:.6f} '
              f'RMSE={values["RMSE"]:.6f} MAE={values["MAE"]:.6f}')

print('\nIMPORTANCIA DE VARIABLES (Random Forest)')
for name, importance in sorted(zip(FEATURES, rf.feature_importances_),
                               key=lambda pair: -pair[1]):
    print(f'  {name}: {importance:.4f}')

# Archivos nuevos: la GUI sigue leyendo model.joblib y metrics.json sin cambios.
MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)
METRICS_OUT.parent.mkdir(parents=True, exist_ok=True)
joblib.dump({'model': rf, 'features': FEATURES}, MODEL_OUT)
with METRICS_OUT.open('w', encoding='utf-8') as file:
    json.dump(results, file, indent=2, ensure_ascii=False)
print(f'\nCANDIDATO CREADO: {MODEL_OUT} | {METRICS_OUT}')
print('NO se han reemplazado model.joblib ni metrics.json.')
