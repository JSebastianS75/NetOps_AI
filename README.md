# NetOps AI – Agente Inteligente para Monitoreo, Diagnóstico y Gestión de Redes SDN/KDN

**Proyecto:** Aplicaciones y Servicios Telemáticos – Énfasis III
**Institución:** Universidad del Cauca

## 1. Arquitectura del Laboratorio (3 Máquinas Virtuales)

| Máquina Virtual | IP Host-Only | Plano | Servicios y Archivos |
| :--- | :--- | :--- | :--- |
| **SDN-RYU** | `192.168.56.103` | Control | Contenedor Docker `ryu-controller` (`ofctl_rest`, `rest_topology`, OpenFlow TCP `6653`, REST HTTP `8080`) |
| **SDN-MININET** | `192.168.56.102` | Datos | Mininet + Open vSwitch (`base_sdn_kdn/nsfnet.py`: 14 switches, 14 hosts, 21 enlaces TCLink) |
| **SDN-APP** | `192.168.56.101` | Aplicación, Conocimiento e IA | Backend Flask (`:5000`), Random Forest (`model.joblib`), GUI Vue 3 + Cytoscape.js, Hermes Agent + Bot de Telegram |

## 2. Estructura del Repositorio

    NetOps_AI/
    ├── README.md                     # Guía de arquitectura, dependencias y despliegue
    ├── docker-compose.yml            # Despliegue aislado en contenedor de Hermes Agent
    ├── base_sdn_kdn/                 # Núcleo base SDN/KDN verificado (NSFNET + Dijkstra + ML + GUI)
    │   ├── nsfnet.py                 # Topología Mininet (apuntando a Ryu 192.168.56.103)
    │   ├── routing.py                # Cálculo de rutas Dijkstra (hops, bw) e instalación de flujos
    │   ├── collector.py              # Lectura de estadísticas de puertos por OFCTL REST
    │   ├── train_final_kdn.py        # Entrenamiento del modelo Random Forest con corte cronológico
    │   ├── server.py                 # API REST Flask (:5000), monitoreo cada 2s y re-enrutamiento ML
    │   ├── model.joblib              # Modelo Random Forest entrenado
    │   ├── metrics.json              # Métricas de evaluación (MSE, RMSE, MAE)
    │   ├── requirements_entorno.txt  # Dependencias Python del plano de aplicación
    │   └── static/index.html         # Interfaz web en Vue 3 y Cytoscape.js
    ├── tools/                        # Herramientas Python controladas para el agente
    │   ├── controller_tools.py       # Estado de Ryu y switches conectados
    │   ├── topology_tools.py         # Consulta de nodos, enlaces y métricas en tiempo real
    │   ├── monitoring_tools.py       # Detección de anomalías y enlaces congestionados
    │   ├── connectivity_tools.py     # Verificación de rutas activas y conectividad
    │   └── routing_tools.py          # Cálculo de rutas alternativas y cambio controlado de algoritmo
    ├── skills/netops-sdn/SKILL.md    # Procedimientos operativos y guardrails de aprobación explícita
    ├── scripts/                      # Automatización de monitoreo periódico y arranque
    │   ├── monitor.py                # Supervisión periódica y envío de alertas proactivas a Telegram
    │   └── start_hermes.sh           # Script de inicio del gateway de Hermes Agent
    ├── config/settings.example.env   # Plantilla de variables de entorno (sin credenciales reales)
    └── logs/                         # Evidencias de auditoría (audit.jsonl) y monitoreo (monitor.jsonl)

## 3. Dependencias y Permisos

1. **Dependencias Python (Plano de Aplicación):**

       pip install -r base_sdn_kdn/requirements_entorno.txt

2. **Variables de entorno y permisos de seguridad (Hermes Agent):**
   Copiar `config/settings.example.env` hacia `~/.hermes/.env`, completar las credenciales y restringir permisos:

       mkdir -p ~/.hermes
       cp config/settings.example.env ~/.hermes/.env
       chmod 600 ~/.hermes/.env

## 4. Orden de Ejecución del Laboratorio

1. **Plano de Control (`SDN-RYU` – `192.168.56.103`):**

       ryu-manager --verbose --observe-links --ofp-tcp-listen-port 6653 ryu.app.ofctl_rest ryu.app.rest_topology

2. **Plano de Datos (`SDN-MININET` – `192.168.56.102`):**

       sudo mn -c && sudo python3 nsfnet.py --traffic

3. **Plano de Aplicación y Conocimiento (`SDN-APP` – `192.168.56.101`):**

       cd ~/Proyecto_KDN && KDN_RECORD_DATASET=0 python3 server.py

   Interfaz web disponible en `http://192.168.56.101:5000`.

4. **Agente NetOps AI y Monitoreo (`SDN-APP`):**

       bash ~/NetOps_AI/scripts/start_hermes.sh
