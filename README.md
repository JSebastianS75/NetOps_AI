# NetOps AI — Agente Inteligente para Gestión de Fallas y Monitoreo SDN

* **Institución:** Universidad del Cauca — Facultad de Ingeniería Electrónica y Telecomunicaciones
* **Programa:** Ingeniería Electrónica y Telecomunicaciones
* **Asignatura:** Énfasis III – Aplicaciones y Servicios Telemáticos (`Microproyecto-2026-2`, Opción 1)
* **Docente:** Javier Alexander Hurtado Guaca
* **Autor:** Juan Sebastian Sánchez Contreras
* **Entrega:** Diciembre de 2026 · **Versión:** `v1.2`

**NetOps AI** incorpora una capa de administración y operación de red **L1/L2** basada en **Hermes Agent** con interfaz conversacional en **Telegram**, desplegada sobre la plataforma backbone **SDN/KDN OpenFlow 1.3 (NSFNET: 14 switches, 14 hosts, 21 enlaces)** del proyecto base.

El agente no reemplaza el plano de control (**Ryu**), el cálculo de caminos (**Dijkstra**) ni el predictor de congestión (**Random Forest**): orquesta herramientas Python auditables para observar el estado real de la red, correlacionar fallas, emitir alertas proactivas y proponer cambios de enrutamiento bajo aprobación humana (*human-in-the-loop*).

---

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
[Hermes Agent · Docker en SDN-APP] <---> [Google Gemini API: gemini-3.5-flash-lite]
        |  Ejecuta skills/tools Python + auditoria en logs/audit.jsonl
        v
[Backend Flask + Random Forest :5000] <---> [Consola Web NOC (Navegador)]
        |  API REST (/stats/* y /v1.0/topology/*)
        v
[Controlador Ryu OpenFlow 1.3 :8080] <---> [Mininet NSFNET (14 OVS, 21 enlaces)]
```

### Decisión de diseño: Google Gemini API frente a Ollama local

Siguiendo el criterio de optimización de hardware del microproyecto, **Hermes Agent** se integró con el endpoint nativo de **Google Gemini API** (`provider: gemini`, `base_url: https://generativelanguage.googleapis.com/v1beta`, modelo activo **`gemini-3.5-flash-lite`** con ventana de `1048576` tokens confirmada en `gateway.log`) en lugar de ejecutar un modelo cuantizado local de 5–6 GB en Ollama. Esto evita saturar la RAM (`3.3 GiB`) y CPU de `SDN-APP`, donde conviven Flask y el predictor ML.

* **Nota de migración del modelo:** durante las pruebas se evaluó primero el alias `gemini-flash-latest` (que presentó errores `HTTP 503 service_unavailable` por demanda temporal) y luego `gemini-2.5-flash` (que devolvió `HTTP 404 NOT_FOUND` al dejar de estar disponible para claves nuevas). El despliegue actual opera fijado en **`gemini-3.5-flash-lite`**.
* **Estabilidad del contenedor:** tanto `scripts/start_hermes.sh` como `docker-compose.yml` pasan `--env-file ~/.hermes/.env` (para que `GEMINI_API_KEY` y Telegram queden en el entorno del proceso) y ejecutan `sleep infinity` como comando principal para que `s6-overlay` mantenga vivo el gateway sin que `main-wrapper.sh` lo aborte mientras inicializa plugins y Telegram.

---

## 2. Cumplimiento de requerimientos (`Opción 1: NetOps AI`)

| Requerimiento | Implementación en NetOps AI |
| :--- | :--- |
| **Administrador L1 y L2 por Telegram** | **L1:** vigilancia continua cada 2 s + cron cada 5 min, detección de fallas/congestión, diagnóstico multifuente, `ping`, `traceroute` y consulta ARP. **L2:** comparación de rutas (`hops`, `bw`, `ml`), cambio de política OpenFlow y verificación poscambio. |
| **Entorno aislado** | Contenedor Docker `hermes-netops` (`scripts/start_hermes.sh`, `docker-compose.yml`), separación física en 3 VMs y ejecución SSH restringida hacia `SDN-MININET`. |
| **Tools y Skills en Python** | 5 módulos en `tools/` gobernados por `skills/netops-sdn/SKILL.md` con salida JSON estructurada y marca de tiempo. |
| **Cron nativo cada 5 minutos** | `crontab` ejecuta `scripts/monitor.py` cada 5 min con bloqueo `fcntl.flock`, deduplicación de alertas y notificaciones de anomalía/recuperación en Telegram. |
| **Flujo proactivo y aprobación humana** | Ante caídas o saturación (`>= 70%`), alerta automática por Telegram; antes de modificar tablas OpenFlow, Hermes propone la ruta alternativa y exige confirmación explícita (*human-in-the-loop*). |
| **Trazabilidad y evidencias** | Bitácoras persistentes en `logs/audit.jsonl` y `logs/monitor.jsonl`, además de la matriz de pruebas `T01`–`T16` en `docs/06_pruebas_y_evidencias.md`. |

---

## 3. Herramientas Python (`tools/`), Skill y flujo L1/L2

Los 5 módulos de `tools/` separan estrictamente las operaciones de **solo lectura** (observabilidad y diagnóstico) de la **escritura protegida** (cambio de rutas):

| Módulo | Permiso | Función principal |
| :--- | :--- | :--- |
| `tools/controller_tools.py` | Solo lectura | Verifica salud y latencia de Ryu (`:8080`), switches conectados (`14/14`, `missing_dpids`) y enlaces dirigidos descubiertos por LLDP (`42`). |
| `tools/topology_tools.py` | Solo lectura | Consulta `/api/topology` en Flask (`:5000`): switches, hosts, enlaces con `bw`/`delay`/`util`/`pred`, nodos/enlaces caídos y algoritmo vigente. |
| `tools/monitoring_tools.py` | Solo lectura | Cruza Ryu y Flask, evalúa carga observada y predicha frente al umbral del `70%` (`0.70`), suma descartes de puerto y genera alertas estructuradas. |
| `tools/connectivity_tools.py` | Solo lectura | Audita reglas OpenFlow de ida y vuelta (`/stats/flow/{dpid}`), traza salto a salto (`traceroute`), consulta tabla ARP y ejecuta `ping` directo en Mininet cuando SSH está habilitado (`--mode ping \| traceroute \| arp \| all`). |
| `tools/routing_tools.py` | Escritura protegida | Subcomandos `current` (ruta activa), `propose` (evalúa `hops`, `bw`, `ml` sin modificar la red) y `apply` (cambia algoritmo vía `POST /api/algorithm`, exige `--approved`, verifica reglas OpenFlow y registra en `logs/audit.jsonl`). |

Ante una consulta o alerta en Telegram, `skills/netops-sdn/SKILL.md` encadena: **`controller_tools` -> `monitoring_tools` -> `connectivity_tools` -> `routing_tools propose` -> confirmación del administrador -> `routing_tools apply` + verificación**.

---

## 4. Estructura del repositorio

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

---

## 5. Monitoreo en vivo, detección de fallas y consola NOC

Sobre la base SDN/KDN del proyecto anterior, NetOps AI añade mecanismos orientados a operación real y fidelidad contra el plano de datos:

* **Complemento al descubrimiento LLDP:** la topología base sigue apoyándose en LLDP (`/v1.0/topology/links`), pero como la expiración LLDP puede tardar hasta ~10 s al caer un nodo o puerto, `_refresh_physical_state()` en `server.py` cruza **`/stats/switches` + `/stats/portdesc/{dpid}` (`OFPPC_PORT_DOWN` / `OFPPS_LINK_DOWN`) + LLDP** para detectar caídas en el mismo ciclo de sondeo (`2 s`).
* **Auditoría real de rutas en `/api/path`:** la interfaz web no dibuja rutas en memoria; recorre salto a salto las reglas activas en `/stats/flow/{dpid}` (`cookie=1`, `OUTPUT:<puerto>`), evitando mostrar caminos fantasma sobre enlaces caídos.
* **Autoconvergencia OpenFlow:** cuando cambia el estado físico de switches o enlaces, `monitor()` purga rutas rotas y ejecuta `install(algo, full=True)` con reintento automático.
* **Alertas consolidadas sin duplicados:** temporizador *debounce* de `5.0 s` en `server.py` para agrupar un nodo caído junto con sus enlaces afectados en una sola notificación de Telegram, coordinado mediante `fcntl.flock` con el cron de `scripts/monitor.py`.
* **Consola visual NOC (`http://192.168.56.101:5000`):** indicadores de nodos y enlaces caídos, ficha `UP`/`DOWN` al seleccionar cada nodo, estado de Hermes/monitor y acciones rápidas (`Ping`, `Recalcular rutas`, `Auditoría rápida`).

---

## 6. Enrutamiento inteligente con Machine Learning (Base SDN/KDN)

`base_sdn_kdn/train_final_kdn.py` entrena un regresor **Random Forest** (`100` estimadores, `max_depth=12`, `random_state=42`) sobre `100.815` registros (`98.583` muestras modelables en `558` sesiones; corte cronológico `80/20`: `78.862` entrenamiento y `19.679` prueba) para predecir la utilización 2 s adelante con 9 variables (`util`, `util_l1`, `util_l2`, `util_l3`, `util_ma5`, `tx_pkts`, `drops`, `bw`, `delay`).

| Subconjunto de prueba | n | RMSE Baseline | RMSE Lineal | RMSE RF | MAE RF |
| :--- | ---: | ---: | ---: | ---: | ---: |
| General | 19.679 | 0.1181 | 0.1111 | 0.1001 | 0.0330 |
| Con tráfico | 18.180 | 0.1216 | 0.1145 | 0.1036 | 0.0349 |
| Carga >= 1% | 6.340 | 0.1824 | 0.1745 | 0.1618 | 0.0774 |
| Carga >= 10% | 4.337 | 0.2035 | 0.1956 | 0.1823 | 0.0995 |

Random Forest obtuvo menor MSE y RMSE que las referencias en los cuatro subconjuntos evaluados. En modo **`ml`**, el costo de cada enlace se pondera como `delay / (1 - min(pred, 0.95))`, desviando el tráfico lejos de enlaces saturados o próximos a congestionarse.

---

## 7. Scripts de simulación y pruebas (`tests/`)

Cada script cumple una función separada para reproducir fallas, congestión y restauración durante pruebas y demostración:

| Script | Uso | Función |
| :--- | :--- | :--- |
| `desactivar_enlace.sh` | `bash tests/desactivar_enlace.sh <sw1> <sw2>` | Desactiva un enlace específico entre dos switches. |
| `activar_enlace.sh` | `bash tests/activar_enlace.sh <sw1> <sw2>` | Restaura un enlace previamente desactivado. |
| `desactivar_nodo.sh` | `bash tests/desactivar_nodo.sh <sw>` | Desconecta un switch de Ryu y baja sus puertos. |
| `activar_nodo.sh` | `bash tests/activar_nodo.sh <sw>` | Reconecta un switch a Ryu y levanta sus puertos. |
| `trafico_medio.sh` | `bash tests/trafico_medio.sh` | Genera carga moderada con `iperf` (~50–60% en enlaces de 5 Mbps). |
| `trafico_alto.sh` | `bash tests/trafico_alto.sh` | Genera saturación (`>= 70%` / `> 85%`) para disparar alertas y desvío ML. |
| `detener_trafico.sh` | `bash tests/detener_trafico.sh` | Detiene únicamente los procesos `iperf` sin modificar nodos ni enlaces. |
| `estado_fallas.sh` | `bash tests/estado_fallas.sh` | Reporta nodos caídos, enlaces caídos y estado de tráfico `iperf`. |
| `activar_todo.sh` | `bash tests/activar_todo.sh` | Restaura los 14 switches OVS y enlaces NSFNET (sin detener tráfico `iperf`). |

---

## 8. Guía rápida de despliegue y validación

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

5. **Validación y evidencias:** abrir `http://192.168.56.101:5000`, consultar la matriz `T01`–`T16` en [`docs/06_pruebas_y_evidencias.md`](docs/06_pruebas_y_evidencias.md), ejecutar los escenarios de `tests/` y revisar las bitácoras reales en `logs/audit.jsonl` y `logs/monitor.jsonl`.

---

## 9. Seguridad y control de versiones

El archivo `.gitignore` excluye `.env`, `*.env` (excepto `*.example.env`), `__pycache__/`, `*.csv`, `logs/cron.log` y `logs/monitor_state.json`. El repositorio contiene únicamente código, documentación, configuración de ejemplo y registros sin credenciales.
