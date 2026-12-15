# Guion de Demostración y Sustentación (5 minutos)

1. **Arquitectura y estado inicial (1 min):** Mostrar pantalla dividida con Telegram y la Consola Visual Web (`http://192.168.56.101:5000`), destacando las 3 VMs (`SDN-MININET`, `SDN-RYU`, `SDN-APP`), los 14 switches, 21 enlaces, el estado activo de Hermes AI y el Monitor cada 5 min.
2. **Consulta operativa por Telegram (1 min):** Solicitar a Hermes el estado de la red y conectividad entre `h1` y `h14`; mostrar cómo invoca las herramientas Python sin inventar valores.
3. **Inyección de falla o congestión en vivo (1.5 min):** En `SDN-MININET`, simular congestión (`iperf`) o caída de enlace (`link s1 s3 down`). Mostrar en la GUI cómo el enlace cambia de estado/color en vivo y cómo llega la alerta proactiva a Telegram.
4. **Diagnóstico, guardrail y aprobación (1.5 min):** Pedir diagnóstico a Hermes, revisar la ruta alternativa propuesta (sin modificar aún la red), aprobar el cambio por Telegram y observar cómo la GUI redibuja la nueva ruta azul (`s1 → s8 → s9 → s12 → s14`) y registra la auditoría en vivo.
