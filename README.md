# NetOps AI — Agente Inteligente para Gestión de Fallas y Monitoreo SDN

* **Institución:** Universidad del Cauca — Facultad de Ingeniería Electrónica y Telecomunicaciones
* **Programa:** Ingeniería Electrónica y Telecomunicaciones
* **Asignatura:** Énfasis III – Aplicaciones y Servicios Telemáticos (`Microproyecto-2026-2`, Opción 1)
* **Docente:** Dr. Óscar Mauricio Caicedo Rendón
* **Autor:** Juan Sebastian Sánchez Contreras (`JSebastianS75`)
* **Entrega:** Diciembre de 2026 · **Versión:** `v1.2`

Plataforma de administración y operación de red **L1/L2** basada en **Hermes Agent** con interfaz conversacional en **Telegram**, integrada sobre una topología backbone **SDN/OpenFlow 1.3 (NSFNET: 14 nodos, 21 enlaces)**, predicción de congestión con **Machine Learning (Random Forest)** y consola web NOC auditada en tiempo real contra las tablas de flujo de **Ryu**.

## 1. Arquitectura distribuida (3 Máquinas Virtuales)

| Máquina Virtual | IP | Componentes principales |
| :--- | :--- | :--- |
| **`SDN-APP`** | `192.168.56.101` | Backend Flask + predictor ML (`:5000`), consola web NOC, contenedor Docker `hermes-netops` (`nousresearch/hermes-agent:stable`) y cron cada 5 min (`scripts/monitor.py`). |
| **`SDN-MININET`** | `192.168.56.102` | Emulación NSFNET en Mininet (`base_sdn_kdn/nsfnet.py`): 14 switches Open vSwitch, 14 hosts (`10.0.0.1`–`10.0.0.14`) y 21 enlaces con ancho de banda y retardo diferenciados. |
| **`SDN-RYU`** | `192.168.56.103` | Controlador OpenFlow 1.3 en Docker (`ryu-controller`) ejecutando `ryu.app.ofctl_rest` y `ryu.app.rest_topology` (`:8080`). |

```text
[Administrador en Telegram]
        |  HTTPS (Consultas L1, alertas proactivas y aprobaciones L2)
        v
[Hermes Agent · Docker en SDN-APP] <---> [Google Gemini API (GEMINI_API_KEY)]
        |  Ejecuta skills/tools Python + auditoria en logs/audit.jsonl
        v
[Backend Flask + Random Forest :5000] <---> [Consola Web NOC (Navegador)]
        |  API REST (/stats/* y /v1.0/topology/*)
        v
[Controlador Ryu OpenFlow 1.3 :8080] <---> [Mininet NSFNET (14 OVS, 21 enlaces)]
```

### Decisión de diseño: Google Gemini API frente a Ollama local
Siguiendo el criterio de optimización de hardware del enunciado, **Hermes Agent** se conectó al endpoint nativo de **Google Gemini API** (`provider: gemini`, `https://generativelanguage.googleapis.com/v1beta`, `gemini-2.5-flash` / `gemini-flash-latest`) en lugar de cargar un modelo cuantizado local de 5–6 GB en Ollama. Esto evita saturar la RAM (`3.3 GiB`) y CPU de `SDN-APP` donde conviven Flask y el predictor ML, manteniendo el aislamiento en Docker, el *tool calling* determinista y la memoria persistente en JSONL.

## 2. Cumplimiento de requerimientos (`Opción 1: NetOps AI`)

| Requerimiento | Implementación en el proyecto |
| :--- | :--- |
| **Administrador L1 y L2 por Telegram** | **L1:** vigilancia cada 2 s + cron 5 min, detección de fallas/congestión, diagnóstico multifuente y `ping`. **L2:** rutas alternativas (`hops`, `bw`, `ml`), reprogramación OpenFlow y verificación poscambio. |
| **Entorno aislado** | Contenedor Docker `hermes-netops` (`scripts/start_hermes.sh`, `docker-compose.yml`), separación física en 3 VMs y ejecución SSH restringida hacia Mininet. |
| **Tools y Skills en Python** | 5 módulos en `tools/` gobernados por `skills/netops-sdn/SKILL.md` (estado Ryu, topología, métricas/alertas, conectividad/traza/ARP y enrutamiento con auditoría). |
| **Cron nativo cada 5 minutos** | `crontab` ejecuta `scripts/monitor.py` cada 5 min con bloqueo `fcntl.flock`, deduplicación y notificaciones de anomalía/recuperación en Telegram. |
| **Flujo proactivo y aprobación humana** | Ante caídas o saturación (`>= 70%`), alerta automática por Telegram; antes de alterar tablas OpenFlow, Hermes propone la alternativa y exige confirmación explícita (*human-in-the-loop*). |

## 3. Estructura del repositorio

```text
NetOps_AI/
├── base_sdn_kdn/
│   ├── server.py                # API REST Flask, sincronizacion OpenFlow, ML y alertas
│   ├── static/index.html        # Consola visual NOC en vivo (topologia, carga y controles)
│   ├── nsfnet.py                # Topologia NSFNET para Mininet (14 switches, 21 enlaces)
│   ├── routing.py               # Calculo de rutas Dijkstra (hops, bw, ml)
│   ├── collector.py             # Recolector de telemetria de enlaces hacia CSV
│   ├── train_final_kdn.py       # Entrenamiento y evaluacion del modelo Random Forest
│   ├── model.joblib             # Modelo entrenado de prediccion de utilizacion
│   ├── metrics.json             # Metricas de evaluacion del modelo (MSE, RMSE, MAE)
│   └── requirements_entorno.txt
├── tools/
│   ├── controller_tools.py      # Estado de switches y LLDP en Ryu
│   ├── topology_tools.py        # Topologia, nodos/enlaces caidos y algoritmo activo
│   ├── monitoring_tools.py      # Utilizacion observada, prediccion ML, descartes y alertas
│   ├── connectivity_tools.py    # Auditoria OpenFlow, ping en Mininet, traceroute y ARP
│   └── routing_tools.py         # Ruta actual, propuesta alternativa, apply y auditoria
├── scripts/
│   ├── start_hermes.sh          # Lanzador reproducible del contenedor hermes-netops
│   └── monitor.py               # Watchdog cada 5 min + alertas consolidadas a Telegram
├── skills/netops-sdn/SKILL.md   # Reglas operativas y gobernanza de Hermes Agent
├── config/settings.example.env  # Plantilla de variables sin credenciales reales
├── tests/                       # 9 scripts .sh de fallas y trafico para Mininet
├── logs/
│   ├── audit.jsonl              # Bitacora persistente de propuestas, aprobaciones y cambios
│   └── monitor.jsonl            # Historial de detecciones, alertas y recuperaciones
├── docs/
│   └── 06_pruebas_y_evidencias.md  # Matriz de pruebas verificadas (T01-T16)
└── docker-compose.yml           # Definicion declarativa del servicio hermes-netops
```

## 4. Enrutamiento inteligente con Machine Learning

`base_sdn_kdn/train_final_kdn.py` entrena un regresor **Random Forest** (`100` estimadores, `max_depth=12`, `random_state=42`) sobre `100.815` registros (`98.583` muestras modelables en `558` sesiones; corte cronológico `80/20`: `78.862` entrenamiento y `19.679` prueba) para predecir la utilización 2 s adelante usando 9 variables (`util`, `util_l1`, `util_l2`, `util_l3`, `util_ma5`, `tx_pkts`, `drops`, `bw`, `delay`).

| Subconjunto de prueba | n | RMSE Baseline | RMSE Lineal | RMSE RF | MAE RF |
| :--- | ---: | ---: | ---: | ---: | ---: |
| General | 19.679 | 0.1181 | 0.1111 | 0.1001 | 0.0330 |
| Con tráfico | 18.180 | 0.1216 | 0.1145 | 0.1036 | 0.0349 |
| Carga >= 1% | 6.340 | 0.1824 | 0.1745 | 0.1618 | 0.0774 |
| Carga >= 10% | 4.337 | 0.2035 | 0.1956 | 0.1823 | 0.0995 |

Random Forest obtuvo menor MSE y RMSE que las referencias en los cuatro subconjuntos evaluados. En modo **`ml`**, el costo de cada enlace se pondera como `delay / (1 - max(pred, util))`, desviando el tráfico lejos de los enlaces saturados.

## 5. Novedades destacadas en `v1.2`

* **Detección física sin espera LLDP:** `_refresh_physical_state()` en `server.py` cruza `/stats/switches` + `/stats/portdesc/{dpid}` (`OFPPC_PORT_DOWN` / `OFPPS_LINK_DOWN`) + LLDP para reflejar caídas al instante.
* **Auditoría real en `/api/path`:** cada ruta dibujada en la GUI se traza salto a salto consultando las reglas activas en `/stats/flow/{dpid}` (`cookie=1`, `OUTPUT:<puerto>`).
* **Autoconvergencia OpenFlow:** ante fallas topológicas, `monitor()` purga rutas rotas y ejecuta `install(algo, full=True)` con protección de errores y reintento automático.
* **Alertas consolidadas en Telegram:** temporizador *debounce* de `5.0 s` en `server.py` + `fcntl.flock` en `scripts/monitor.py` para agrupar un nodo caído junto con sus enlaces en una sola alerta sin duplicados con el cron.
* **Consola NOC operativa:** indicadores de nodos y enlaces caídos, ficha `UP`/`DOWN` por nodo y acciones rápidas (`Ping`, `Recalcular rutas`, `Auditoría rápida`).

## 6. Guía rápida de despliegue y validación

1. **`SDN-RYU` (`192.168.56.103`):** iniciar `ryu-controller` ejecutando `ryu.app.ofctl_rest` y `ryu.app.rest_topology` en el puerto `8080`.
2. **`SDN-MININET` (`192.168.56.102`):** lanzar `base_sdn_kdn/nsfnet.py` apuntando al controlador en `192.168.56.103`.
3. **`SDN-APP` (`192.168.56.101`):** copiar `config/settings.example.env` a `~/.hermes/.env` (`chmod 600`), completar `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USERS` y `TELEGRAM_HOME_CHANNEL`, e instalar `base_sdn_kdn/requirements_entorno.txt`.
4. **Arrancar backend, agente y cron en `SDN-APP`:**

```bash
cd ~/NetOps_AI/base_sdn_kdn && KDN_RECORD_DATASET=0 python3 server.py
bash ~/NetOps_AI/scripts/start_hermes.sh
```

```text
*/5 * * * * /usr/bin/python3 /home/juanss/NetOps_AI/scripts/monitor.py >> /home/juanss/NetOps_AI/logs/cron.log 2>&1
```

5. **Validación y evidencias:** consola web en `http://192.168.56.101:5000`, matriz `T01`–`T16` en [`docs/06_pruebas_y_evidencias.md`](docs/06_pruebas_y_evidencias.md), scripts de prueba en `tests/` (`desactivar_nodo.sh`, `trafico_alto.sh`, `activar_todo.sh`, etc.) y registros reales en `logs/audit.jsonl` y `logs/monitor.jsonl`.

## 7. Seguridad y control de versiones

El archivo `.gitignore` excluye `.env`, `*.env` (excepto `*.example.env`), `__pycache__/`, `*.csv`, `logs/cron.log` y `logs/monitor_state.json`. El repositorio contiene únicamente código, documentación, configuración de ejemplo y registros sin credenciales.
