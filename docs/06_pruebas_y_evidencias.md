# Matriz de Pruebas y Evidencias (T01–T16) — NetOps AI

| ID | Prueba | Comando / Acción | Resultado Verificado | Estado |
| :--- | :--- | :--- | :--- | :---: |
| **T01** | Estado de Ryu | `python3 tools/controller_tools.py --pretty` | 14 switches OF 1.3 en `192.168.56.103:8080` | Cumplido |
| **T02** | Topología | `python3 tools/topology_tools.py --pretty` | 14 OVS, 14 hosts (`10.0.0.1`–`14`), 21 enlaces NSFNET | Cumplido |
| **T03** | Métricas | `python3 tools/monitoring_tools.py --pretty` | Utilización (`util`), predicción ML (`pred`) y alertas | Cumplido |
| **T04** | Conectividad | `python3 tools/connectivity_tools.py --mode ping --src 1 --dst 14` | Reglas OpenFlow verificadas; ping extremo a extremo pendiente de evidencia de ejecución real en Mininet | Pendiente de revalidación |
| **T05** | Telegram | Consulta al bot de Hermes Agent | Diagnóstico basado en herramientas sin datos inventados | Cumplido |
| **T06** | Cron 5 min | `crontab -l` (`*/5 * * * * .../scripts/monitor.py`) | Registro continuo en `logs/monitor.jsonl` | Cumplido |
| **T07** | Alerta proactiva | `~/tests/trafico_alto.sh` o caída de nodo/enlace | Notificación automática en Telegram y `monitor.jsonl` | Cumplido |
| **T08** | Multi-fuente | Diagnóstico integral en Telegram | Encadena controller, topology, monitoring y connectivity | Cumplido |
| **T09** | Propuesta | `python3 tools/routing_tools.py propose --src 1 --dst 14` | Evalúa `hops`, `bw`, `ml` sin alterar flujos | Cumplido |
| **T10** | Guardrail | Solicitud de re-enrutamiento | Exige aprobación explícita antes de aplicar cambios | Cumplido |
| **T11** | Remediación | Confirmación `"si apruebo"` en Telegram | Cambia algoritmo vía `/api/algorithm` | Cumplido |
| **T12** | Verificación | Auditoría poscambio + ping real `h1 -> h14` | Requiere confirmar `dataplane_ping.executed=true` y `ping_ok=true`, además de reglas OpenFlow y GUI | Pendiente de revalidación |
| **T13** | Auditoría | `cat logs/audit.jsonl` | Timestamp, aprobador, ruta previa/nueva y verificación | Cumplido |
| **T14** | Errores | Enlace o switch caído | Reporte explícito sin métricas inventadas | Cumplido |
| **T15** | Autoconvergencia | Caída de `s6`, `s12`, `s8` en Mininet | Recálculo automático `full=True` y alerta consolidada | Cumplido |
| **T16** | Congestión + ML | `trafico_alto.sh` + Telegram (`s1-s3` 79.6%, `s3-s6` 90.0%) | Alerta → propuesta `ml` → aprobación → desvío `s1->s8->s9->s12->s14` | Cumplido |
