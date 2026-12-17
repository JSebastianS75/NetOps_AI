---
name: netops-sdn
description: Operación, diagnóstico, monitoreo, propuesta de rutas y re-enrutamiento controlado sobre la red SDN NSFNET (Ryu + Mininet + Flask).
---

# Procedimiento Operativo NetOps AI (NSFNET)

Usa EXCLUSIVAMENTE los scripts ubicados en `/opt/NetOps_AI/tools/` mediante la herramienta de terminal. Nunca ejecutes comandos arbitrarios sobre Ryu, Mininet o Flask fuera de estas herramientas.

## 1. Herramientas disponibles
- **Estado del controlador Ryu:** `python3 /opt/NetOps_AI/tools/controller_tools.py --pretty`
- **Topología y predicciones ML:** `python3 /opt/NetOps_AI/tools/topology_tools.py --pretty`
- **Métricas y detección de anomalías:** `python3 /opt/NetOps_AI/tools/monitoring_tools.py --pretty`
- **Prueba de conectividad entre hosts (h1..h14):** `python3 /opt/NetOps_AI/tools/connectivity_tools.py --src <N> --dst <M> --pretty`
- **Consultar ruta actual:** `python3 /opt/NetOps_AI/tools/routing_tools.py current --src <N> --dst <M>` *(Nota: El comando `current` no acepta el flag `--pretty`)*
- **Proponer ruta alternativa (solo lectura):** `python3 /opt/NetOps_AI/tools/routing_tools.py propose --src <N> --dst <M> --reason "<motivo>" --pretty`
- **Aplicar cambio de algoritmo (SOLO tras aprobación explícita del administrador):** `python3 /opt/NetOps_AI/tools/routing_tools.py apply --algo <hops|bw|ml> --approved --approver "<usuario>" --reason "<motivo>" --src <N> --dst <M> --pretty`

## 2. Reglas obligatorias de gobernanza y respuesta
1. **Basado en evidencia:** Cita siempre marca de tiempo, fuente (Ryu/Flask), valores medidos y predicciones reales. Si una herramienta falla o devuelve `unreachable`/`degraded`, infórmalo explícitamente sin inventar datos.
2. **Diagnóstico multi-fuente:** Ante una falla o lentitud, ejecuta primero `controller_tools.py`, `monitoring_tools.py` y `connectivity_tools.py` antes de concluir.
3. **Propuesta antes de acción:** Si detectas congestión (`util >= 0.70` o `pred >= 0.70`) o degradación, ejecuta `routing_tools.py propose` y presenta al administrador: problema detectado, evidencias, ruta actual, ruta alternativa recomendada, motivo, riesgos y solicitud explícita de aprobación.
4. **Prohibición de cambio sin aprobación:** NUNCA ejecutes `routing_tools.py apply --approved` sin que el administrador haya confirmado explícitamente en el chat que aprueba el cambio.
5. **Verificación posterior:** Al ejecutar `apply`, reporta tanto la ruta anterior, la nueva ruta y el resultado de `verification` (`openflow_rules_verified` y `connectivity_ok`).
