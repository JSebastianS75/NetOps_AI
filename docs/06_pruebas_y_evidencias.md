# Matriz de Pruebas y Evidencias Reproducibles (T01–T14) — NetOps AI

| ID | Prueba | Comando / Acción | Resultado Verificado | Estado |
| :--- | :--- | :--- | :--- | :--- |
| **T01** | Consulta de estado de Ryu | `python3 tools/controller_tools.py --pretty` | `ryu_online: true`, 14 switches conectados vía OFCTL REST (`192.168.56.103:8080`) | Cumplido |
| **T02** | Consulta de topología | `python3 tools/topology_tools.py --pretty` | 14 switches OVS, 14 hosts (`10.0.0.1`–`14`), 21 enlaces NSFNET | Cumplido |
| **T03** | Estadísticas de enlaces | `python3 tools/monitoring_tools.py --pretty` | Utilización observada (`util`), predicción Random Forest (`pred`), paquetes y descartes | Cumplido |
| **T04** | Conectividad, Traceroute y ARP | `python3 tools/connectivity_tools.py --mode all --src 1 --dst 14 --pretty` | Reglas OpenFlow bidireccionales verificadas, traza salto a salto y tabla ARP | Cumplido |
| **T05** | Integración Telegram | Mensaje a bot Hermes (`@netops_ai_bot` / usuario autorizado) | Respuesta estructurada basada en herramientas reales de `SDN-APP` | Cumplido |
| **T06** | Monitoreo periódico (5 min) | `crontab -l` (`*/5 * * * * .../scripts/monitor.py`) | Ejecución continua registrada en `logs/monitor.jsonl` | Cumplido |
| **T07** | Alerta proactiva reproducible | Simulación de congestión (`iperf`) o caída de enlace (`link s1 s3 down`) | Alerta automática en `logs/monitor.jsonl` y notificación Telegram | Cumplido |
| **T08** | Diagnóstico multi-fuente | Consulta de estado/alerta en Telegram | Encadenamiento de `controller`, `topology`, `monitoring` y `connectivity` | Cumplido |
| **T09** | Propuesta sin modificar red | `python3 tools/routing_tools.py --action propose --src 1 --dst 14` | Calcula ruta alternativa sin alterar tablas de flujo activas | Cumplido |
| **T10** | Guardrail de aprobación | Solicitud de re-enrutamiento sin confirmación explícita | Hermes bloquea escritura hasta recibir aprobación explícita del administrador | Cumplido |
| **T11** | Cambio de ruta autorizado | `python3 tools/routing_tools.py --action apply --algo ml --approved-by "Sebastian Sanchez"` | Actualización de reglas OpenFlow vía `/api/algorithm` | Cumplido |
| **T12** | Verificación posterior | Verificación automática post-cambio en `apply_reroute` | `connectivity_ok: true` y actualización en vivo en GUI (`http://192.168.56.101:5000`) | Cumplido |
| **T13** | Auditoría completa | `cat logs/audit.jsonl` | Registro JSONL con `timestamp`, `approved_by`, `before_path`, `after_path` y `verification` | Cumplido |
| **T14** | Manejo de errores controlado | Consulta con servicio detenido o enlace caído | Reporta fallo explícito sin inventar métricas ni declarar éxito falso | Cumplido |
