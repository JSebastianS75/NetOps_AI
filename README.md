# NetOps AI — Agente inteligente para monitoreo y remediación SDN

**Universidad del Cauca · Facultad de Ingeniería Electrónica y Telecomunicaciones**
**Programa:** Ingeniería Electrónica y Telecomunicaciones
**Asignatura:** Énfasis III — Aplicaciones y Servicios Telemáticos
**Microproyecto:** 2026-2 · Opción 1 — NetOps AI
**Docente:** Javier Alexander Hurtado Guaca
**Autor:** Juan Sebastian Sánchez Contreras
**Documentación:** v1.4 · Diciembre de 2026

---

## 1. Descripción general

**NetOps AI** es un prototipo de administración inteligente para supervisar, diagnosticar y asistir en la operación de una red SDN basada en la topología NSFNET. Integra **Hermes Agent** como agente conversacional, **Telegram** como canal de interacción, herramientas de operación escritas en **Python**, un controlador **Ryu/OpenFlow 1.3**, una red emulada con **Mininet/Open vSwitch** y un backend **Flask** que expone telemetría, rutas y servicios para la consola web NOC.

El agente no sustituye al controlador SDN ni instala directamente protocolos de enrutamiento. Interpreta solicitudes y coordina herramientas Python que consultan el estado de la infraestructura y, cuando corresponde, solicitan al backend un cambio de política de rutas.

### Objetivos funcionales

- Supervisar el estado de la infraestructura SDN y detectar anomalías.
- Consultar switches, enlaces, utilización, predicciones y descartes.
- Diagnosticar conectividad entre hosts mediante herramientas de red y consultas OpenFlow.
- Informar al operador por Telegram y emitir alertas proactivas.
- Evaluar políticas de enrutamiento por saltos (hops), ancho de banda (bw) y predicción ML (ml).
- Presentar propuestas de remediación y esperar autorización humana antes de solicitar cambios.
- Verificar el resultado y conservar registros de monitoreo y auditoría.

---

## 2. Arquitectura distribuida

El laboratorio se distribuye en tres máquinas virtuales:

| Máquina virtual | IP | Responsabilidad | Componentes |
|---|---|---|---|
| **SDN-APP** | 192.168.56.101 | Aplicación y administración | Backend Flask, modelo ML, consola web NOC, Hermes Agent en Docker, herramientas Python y cron |
| **SDN-MININET** | 192.168.56.102 | Plano de datos emulado | Mininet, Open vSwitch, hosts y enlaces NSFNET |
| **SDN-RYU** | 192.168.56.103 | Plano de control | Controlador Ryu, API REST OpenFlow y descubrimiento de topología |

### Topología NSFNET

- **14 switches** Open vSwitch: s1 a s14.
- **14 hosts**: h1 a h14, con direcciones 10.0.0.1 a 10.0.0.14.
- **21 enlaces** entre switches, con parámetros de ancho de banda y retardo.
- Control de los switches mediante **OpenFlow 1.3**.

### Vista lógica

~~~text
                Administrador / Operador
                         |
                    Telegram
                         |
                 Hermes Agent (Docker)
                         |
                 Skill: netops-sdn
                         |
               Herramientas Python
             /          |           \
     Diagnóstico    Monitoreo    Enrutamiento
             \          |           /
                  Backend Flask
                  API REST :5000
                         |
                  Controlador Ryu
                  REST :8080
                  OpenFlow :6653
                         |
                 Open vSwitch / Mininet
                    NSFNET 14/14/21
                         |
                    Hosts h1...h14

        Navegador web <----> Consola NOC (Flask)
~~~

### Puertos y endpoints principales

| Servicio | Dirección de referencia | Uso |
|---|---|---|
| Flask | http://192.168.56.101:5000 | Backend y consola web |
| Ryu REST | http://192.168.56.103:8080 | Estadísticas OpenFlow y topología |
| OpenFlow | 192.168.56.103:6653 | Conexión de switches con Ryu |
| Switches | /stats/switches | Switches conectados |
| Flujos | /stats/flow/{dpid} | Reglas instaladas |
| Topología LLDP | /v1.0/topology/links | Enlaces descubiertos |
| API de aplicación | /api/topology | Topología, métricas y algoritmo |
| API de rutas | /api/path?src=1&dst=14 | Ruta entre hosts |
| API de algoritmo | POST /api/algorithm | Cambio de política de enrutamiento |

Las direcciones corresponden al laboratorio documentado. Si se cambian las IP de las VM, deben actualizarse las variables de entorno y la configuración de Mininet.

---

## 3. Tecnologías

| Tecnología | Función |
|---|---|
| Python 3 | Backend, herramientas de operación, monitoreo e integración |
| Ryu | Controlador SDN y API REST |
| OpenFlow 1.3 | Protocolo entre controlador y switches |
| Open vSwitch | Switches virtuales |
| Mininet | Emulación de hosts, switches y enlaces |
| Flask | API REST, lógica de rutas e integración de la consola |
| Random Forest | Predicción de utilización de enlaces en modo ML |
| Hermes Agent | Agente conversacional que coordina herramientas |
| Telegram | Interacción con el agente y canal de alertas |
| Docker | Ejecución aislada del agente Hermes |
| Vue 3 / Cytoscape | Interfaz web y representación de la topología |
| cron | Ejecución periódica del monitor |

### Modelo de lenguaje y predictor ML

La configuración actual de Hermes utiliza la API de Google Gemini. Las credenciales se cargan desde el archivo privado ~/.hermes/.env y no deben almacenarse en el repositorio. El proveedor y el modelo dependen de la configuración efectiva de Hermes en el entorno desplegado.

El modelo conversacional y el predictor Random Forest cumplen funciones diferentes: Hermes interpreta las solicitudes y coordina herramientas; Random Forest estima utilización de enlaces para el modo de enrutamiento ML.

---

## 4. Modos de enrutamiento

El backend permite seleccionar tres políticas. El operador puede cambiar entre ellas desde la interfaz web o mediante la herramienta de enrutamiento del agente.

| Modo | Criterio | Interpretación |
|---|---|---|
| **hops** | Número de saltos | Busca una ruta con menor cantidad de enlaces |
| **bw** | Ancho de banda | Utiliza el ancho de banda como criterio de costo |
| **ml** | Retardo y utilización predicha | Penaliza enlaces con mayor utilización observada o estimada |

En el modo ML, la herramienta de rutas calcula el costo de enlace con el retardo y la utilización máxima entre la medida y la predicción, con un límite superior:

~~~python
cost = delay / (1 - min(max(pred, util), 0.95))
~~~

La ruta elegida depende de la topología y las métricas disponibles en el momento de la consulta. Dos políticas pueden seleccionar el mismo camino si ese camino tiene el menor costo para ambas; no se debe asumir que cada algoritmo producirá siempre una ruta distinta.

---

## 5. Hermes Agent, Skill y herramientas Python

Hermes utiliza la Skill **netops-sdn**, definida en skills/netops-sdn/SKILL.md. La Skill establece el procedimiento operativo y dirige al agente hacia herramientas Python concretas. Las herramientas devuelven resultados estructurados, con estado y marca de tiempo.

### Herramientas

| Archivo | Tipo | Responsabilidad |
|---|---|---|
| tools/controller_tools.py | Solo lectura | Consulta Ryu, switches conectados, switches LLDP, enlaces dirigidos y latencia |
| tools/topology_tools.py | Solo lectura | Consulta topología, hosts, switches, enlaces caídos y algoritmo activo |
| tools/monitoring_tools.py | Solo lectura | Correlaciona Ryu y Flask, utilización observada/predicha, descartes y anomalías |
| tools/connectivity_tools.py | Solo lectura | Verifica reglas OpenFlow, rutas, ping/traceroute en Mininet cuando SSH está disponible y ARP |
| tools/routing_tools.py | Lectura y cambio controlado | Consulta ruta, propone alternativas y aplica un algoritmo cuando recibe --approved |

### Flujo de diagnóstico

1. Consultar el estado del controlador Ryu.
2. Consultar topología y algoritmo activo.
3. Consultar métricas, enlaces caídos, congestión y descartes.
4. Verificar conectividad entre los hosts solicitados.
5. Consultar la ruta actual y, si corresponde, evaluar alternativas.
6. Presentar hallazgos diferenciando mediciones, predicciones y verificaciones del plano de control.

### Flujo de propuesta y remediación

1. **Diagnóstico:** se recopilan evidencias de la red.
2. **Propuesta:** se evalúan hops, bw y ml.
3. **Solicitud de autorización:** el agente presenta el cambio propuesto al operador.
4. **Rechazo:** si no se concede autorización, la herramienta bloquea la operación y no solicita el cambio al backend.
5. **Aprobación:** tras una confirmación explícita en la conversación, el agente ejecuta la herramienta con --approved.
6. **Verificación:** se consulta la ruta resultante, las reglas OpenFlow y la conectividad.
7. **Auditoría:** la operación se registra en logs/audit.jsonl.

**Alcance de la autorización:** la Skill instruye al agente a esperar aprobación explícita. En el código Python, --approved es una bandera booleana: la función comprueba que esté presente, pero no valida criptográficamente la identidad del aprobador ni constituye por sí sola un sistema de autorización independiente. La identidad y los permisos de Telegram deben protegerse mediante la configuración de acceso de Hermes. No se debe exponer el bot ni la API de Flask a redes no confiables.

---

## 6. Monitoreo y alertas

El proyecto combina dos mecanismos complementarios:

### Monitoreo del backend

El backend Flask consulta periódicamente las estadísticas del controlador y actualiza el estado de la topología. En la configuración validada del laboratorio, el sondeo del backend se realiza aproximadamente cada **2 segundos**. También actualiza el estado físico de switches y puertos, además de la información de descubrimiento LLDP.

Cuando detecta cambios de estado, el backend puede recalcular rutas para mantener conectividad y generar notificaciones de eventos.

### Monitor programado con cron

scripts/monitor.py se ejecuta mediante el **programador nativo de Hermes Agent (Hermes Cron)** cada **5 minutos**, en modo `--no-agent`. El trabajo programado invoca un script auxiliar que ejecuta el monitor dentro del contenedor Hermes. El script consulta las herramientas de monitoreo, compara la utilización con el umbral configurado y gestiona directamente las alertas de Telegram. El cron de Hermes coordina la ejecución periódica; el envío de alertas lo realiza `scripts/monitor.py` cuando detecta una condición que requiere notificación.

- Umbral predeterminado: **0.70 (70 %)**.
- Considera utilización observada y predicción de utilización.
- Mantiene estado para evitar notificaciones repetidas.
- Puede enviar alertas de anomalía y recuperación.
- Incluye una opción de prueba de envío: --test-alert.

**Los intervalos son distintos:** el sondeo del backend y la tarea cron son procesos separados. La ejecución del cron cada cinco minutos no significa que todas las consultas del backend ocurran cada cinco minutos.

---

## 7. Consola web NOC

La consola web se sirve desde Flask y permite observar la infraestructura desde un navegador. La interfaz utiliza Vue 3 y Cytoscape para representar la topología y sus elementos.

Funciones de la consola:

- Visualización del controlador, switches, hosts y enlaces.
- Estado y métricas disponibles de los enlaces.
- Representación de rutas entre hosts.
- Consulta y selección del algoritmo de enrutamiento.
- Indicadores del estado del agente y de la supervisión.
- Acciones de consulta y diagnóstico disponibles en la aplicación.

Dirección de referencia: **http://192.168.56.101:5000**

La interfaz es un cliente de Flask; Ryu continúa siendo el controlador SDN.

---

## 8. Estructura del repositorio

~~~text
NetOps_AI/
├── base_sdn_kdn/
│   ├── server.py                  # Backend Flask, API, monitoreo y rutas
│   ├── static/
│   │   └── index.html             # Consola web NOC
│   ├── nsfnet.py                  # Topología NSFNET para Mininet
│   ├── routing.py                 # Lógica de rutas de la base SDN/KDN
│   ├── collector.py               # Recolección de telemetría
│   ├── train_final_kdn.py         # Entrenamiento/evaluación del predictor
│   ├── model.joblib               # Modelo Random Forest usado por el backend
│   ├── metrics.json               # Métricas registradas del modelo
│   └── requirements_entorno.txt   # Dependencias del entorno base
├── tools/
│   ├── controller_tools.py        # Estado del controlador
│   ├── topology_tools.py          # Topología
│   ├── monitoring_tools.py        # Métricas y anomalías
│   ├── connectivity_tools.py      # Conectividad, traceroute y ARP
│   └── routing_tools.py           # Consulta, propuesta y aplicación de rutas
├── scripts/
│   ├── start_hermes.sh            # Inicio del contenedor Hermes
│   └── monitor.py                 # Monitor programado y alertas Telegram
├── skills/
│   └── netops-sdn/
│       └── SKILL.md               # Procedimiento operativo del agente
├── config/
│   └── settings.example.env       # Plantilla sin secretos
├── datasets/
│   ├── README.md                  # Descripción, variables y limitaciones
│   └── nsfnet_dataset_100815.csv  # Dataset de telemetría NSFNET
├── tests/
│   ├── _nsfnet_map.py             # Mapa de enlaces y puertos NSFNET
│   └── ...                        # Escenarios de falla y generación de tráfico
├── docs/
│   └── 06_pruebas_y_evidencias.md # Matriz de pruebas T01–T16
├── logs/                          # Registros de auditoría y monitoreo
└── docker-compose.yml             # Definición del contenedor Hermes
~~~

Los datos de ejecución, credenciales y registros locales pueden estar excluidos del control de versiones. La presencia de una ruta en este árbol no implica que los registros generados durante una ejecución estén incluidos en GitHub.

### Dataset de telemetría NSFNET

El archivo `datasets/nsfnet_dataset_100815.csv` contiene 100.815 registros históricos de telemetría, distribuidos en nueve columnas. En las verificaciones realizadas se encontraron cero valores nulos y cero filas duplicadas.

La documentación de las variables, el uso previsto en Machine Learning, las limitaciones y el hash SHA-256 se encuentran en `datasets/README.md`.

El script `base_sdn_kdn/train_final_kdn.py` construye características temporales y genera un modelo y métricas candidatos. Su ejecución no implica la sustitución automática del modelo activo del backend.

**Limitación del conjunto:** la variable `drops` contiene únicamente valores cero. Por tanto, estos datos no permiten evaluar adecuadamente la predicción de descartes de paquetes.

### Auxiliar de pruebas NSFNET

El archivo `tests/_nsfnet_map.py` define los 21 enlaces de la topología y permite obtener los 42 pares de puertos dirigidos. Los scripts de activación, desactivación y consulta de fallas que lo importan necesitan este auxiliar para funcionar.

El archivo fue incorporado al repositorio local y su compilación con Python fue verificada. La reproducibilidad desde una clonación limpia deberá comprobarse una vez publicado en GitHub.

---

## 9. Instalación y despliegue

Esta guía describe el orden de arranque del laboratorio. Los comandos deben ejecutarse en la VM indicada y adaptarse si cambian las rutas de usuario o direcciones IP.

### 9.1. SDN-RYU — controlador

Iniciar el contenedor Ryu con las aplicaciones REST necesarias para OpenFlow y descubrimiento de topología. REST debe estar disponible en el puerto 8080 y OpenFlow en el 6653.

Ejemplo de ejecución Docker (la imagen y el comando deben corresponder a la imagen Ryu preparada para el laboratorio):

~~~bash
sudo docker run --rm --name ryu-controller --network host ryu-controller
~~~

Comprobar que el controlador inicia sin errores y que los puertos requeridos están escuchando.

### 9.2. SDN-MININET — topología

Iniciar Mininet utilizando el archivo de topología del proyecto y apuntar los switches al controlador SDN-RYU (192.168.56.103, puerto 6653). Mantener la topología activa durante las pruebas.

Archivo de referencia: **base_sdn_kdn/nsfnet.py**.

Desde la consola Mininet se pueden realizar pruebas de conectividad:

~~~text
mininet> h1 ping -c 4 h14
mininet> h14 ping -c 4 h1
~~~

### 9.3. SDN-APP — backend

Clonar el repositorio y preparar el entorno Python de acuerdo con las dependencias del proyecto. Configurar las direcciones de Ryu, Flask y Mininet según la red del laboratorio.

Iniciar el backend:

~~~bash
cd ~/NetOps_AI/base_sdn_kdn
KDN_RECORD_DATASET=0 python3 server.py
~~~

El backend debe quedar escuchando en el puerto 5000.

### 9.4. Configurar Hermes y Telegram

Crear el archivo privado a partir de la plantilla:

~~~bash
mkdir -p ~/.hermes
cp ~/NetOps_AI/config/settings.example.env ~/.hermes/.env
chmod 600 ~/.hermes/.env
nano ~/.hermes/.env
~~~

Completar los valores reales de Gemini y Telegram. No publicar el contenido de este archivo, no copiar tokens en capturas ni incluirlos en commits.

| Variable | Propósito |
|---|---|
| GEMINI_API_KEY | Credencial del proveedor LLM |
| GEMINI_BASE_URL | Endpoint del proveedor |
| TELEGRAM_BOT_TOKEN | Token privado del bot |
| TELEGRAM_ALLOWED_USERS | Identificadores autorizados según la configuración de Hermes |
| TELEGRAM_HOME_CHANNEL | Chat o canal de notificaciones |
| RYU_REST_URL | URL REST de Ryu |
| FLASK_API_URL | URL del backend Flask |
| MININET_SSH_HOST | Host SSH usado por las pruebas de dataplane |
| UTIL_WARN_THRESHOLD | Umbral de utilización para alertas |
| NETOPS_AUDIT_LOG | Ruta del registro de auditoría dentro del contenedor |

Iniciar Hermes:

~~~bash
bash ~/NetOps_AI/scripts/start_hermes.sh
~~~

El lanzador inicia el contenedor `hermes-netops` con red del host y monta el repositorio en `/opt/NetOps_AI` y el directorio privado de Hermes en `/opt/data`. El contenedor debe permanecer activo para atender Telegram y ejecutar sus tareas programadas.

### 9.5. Programar el monitor con Hermes Cron

La tarea periódica se administra mediante el **cron nativo de Hermes Agent**, no mediante el crontab del sistema operativo. En la configuración validada de este laboratorio, el trabajo tiene estas características:

- Nombre: `NetOps AI - Monitor NSFNET`.
- Identificador actual: `7081364e06c7` (puede cambiar al recrear la tarea).
- Frecuencia: cada cinco minutos (`*/5 * * * *`).
- Zona horaria: `America/Bogota`.
- Skill habilitada: `netops-sdn`.
- Monitor de eventos: `netops_event_monitor.py`, ubicado en `/opt/data/scripts/`.
- Entrega: Telegram cuando el agente produce una notificación.

Consultar la configuración y el historial desde SDN-APP:

~~~bash
sudo docker exec hermes-netops sh -lc 'hermes cron list'
sudo docker exec hermes-netops sh -lc 'hermes cron runs 7081364e06c7'
~~~

El monitor de eventos consulta las métricas y emite una salida estructurada del estado de la red. Hermes utiliza los cambios relevantes de esa salida para ejecutar el flujo del agente. Una ejecución sin cambios puede terminar sin enviar un mensaje. El monitor auxiliar actual no debe confundirse con el script histórico `scripts/monitor.py`, que se utilizó en una configuración anterior del cron.

La detección de anomalías y el envío de alertas también dejan trazabilidad en `logs/monitor.jsonl`. La prueba de una alerta debe documentarse con el evento registrado y el mensaje realmente recibido en Telegram; no se debe inferir el origen de una notificación únicamente por coincidir temporalmente con una ejecución del cron.

---

## 10. Validación y demostración

### Consultas básicas

Ejecutar en SDN-APP:

~~~bash
python3 ~/NetOps_AI/tools/controller_tools.py --pretty
python3 ~/NetOps_AI/tools/topology_tools.py --pretty
python3 ~/NetOps_AI/tools/monitoring_tools.py --pretty
python3 ~/NetOps_AI/tools/connectivity_tools.py --src 1 --dst 14 --pretty
python3 ~/NetOps_AI/tools/routing_tools.py current --src 1 --dst 14
~~~

En SDN-MININET, desde la consola mininet>:

~~~text
h1 ping -c 4 h14
h14 ping -c 4 h1
~~~

Para probar el envío de una alerta:

~~~bash
cd ~/NetOps_AI
python3 scripts/monitor.py --test-alert
~~~

### Pruebas de fallos, convergencia y recuperación de topología

Además de las pruebas de remediación conversacional, se realizaron pruebas operativas manipulando la topología desde Mininet:

- Deshabilitar individualmente enlaces entre switches y observar cómo cambia la topología disponible.
- Deshabilitar varios enlaces (incluidas pruebas con dos, tres y cuatro enlaces) y comprobar que el backend vuelve a calcular las rutas usando los enlaces que permanecen activos.
- Deshabilitar switches/nodos y comprobar que las rutas que dependían de ellos dejan de utilizarse y se recalculan cuando existe un camino alternativo.
- Observar la actualización de la ruta en la consola web NOC mientras cambia el estado físico de la red.
- Restablecer enlaces y switches y comprobar la recuperación de la topología y de las rutas.
- Verificar las notificaciones de Telegram asociadas a los cambios físicos y a la recuperación/estabilización de la red.

El backend sondea el estado físico aproximadamente cada 2 segundos. Cuando detecta un cambio en el conjunto de switches o enlaces activos, purga rutas que ya no son válidas y solicita una instalación completa de rutas para la política activa. Además, programa una comprobación del monitor para notificar el evento por Telegram. La notificación de recuperación se genera cuando el monitor detecta que la red vuelve a estar estable.

Estas pruebas demuestran **detección de cambios físicos, recálculo de rutas y notificación de eventos**. No deben confundirse con la remediación conversacional: en este escenario la reacción ante el cambio físico es automática, mientras que el cambio de política solicitado por Hermes requiere aprobación.

### Guion de prueba integral de remediación

1. Solicitar por Telegram un diagnóstico de NSFNET.
2. Pedir al agente evaluar una ruta alternativa sin modificar la red.
3. Revisar la propuesta: algoritmo, ruta actual, alternativa y justificación.
4. Rechazar la propuesta y comprobar que queda bloqueada y el algoritmo permanece igual.
5. Autorizar expresamente una propuesta.
6. Comprobar que cambia el algoritmo y se actualizan las reglas OpenFlow.
7. Ejecutar ping real entre h1 y h14 desde Mininet.
8. Revisar el registro de auditoría y mostrar la topología en la consola NOC.

### Evidencia funcional obtenida en el laboratorio

En una prueba de remediación reportada en el laboratorio, se recorrió el escenario entre h1 y h14:

| Etapa | Resultado observado |
|---|---|
| Diagnóstico inicial | Ryu reportado saludable; 14/14 switches y 42 enlaces dirigidos LLDP |
| Estado inicial | Algoritmo ml; ruta s1 → s8 → s9 → s12 → s14 |
| Propuesta | Alternativa bw; ruta s1 → s3 → s6 → s14 |
| Rechazo sin --approved | executed: false, status: blocked_pending_approval; se mantuvo ML y la ruta original |
| Autorización explícita | La herramienta aplicó bw; el reporte indicó 23 reglas de flujo actualizadas |
| Verificación de control | Se reportó openflow_rules_verified: true; esto acredita reglas OpenFlow, no por sí solo tráfico extremo a extremo. |
| Plano de datos | La evidencia de ping debe provenir de una ejecución real en Mininet; si SSH/ping no se ejecuta, el resultado se informa como no verificado. |

La matriz ampliada de escenarios está en **docs/06_pruebas_y_evidencias.md**. Algunas pruebas documentadas corresponden a ejecuciones realizadas en el laboratorio y no a una ejecución automatizada desde una clonación limpia; en particular, los scripts de fallos de enlace dependen del auxiliar señalado arriba. Los resultados corresponden a las condiciones de esa ejecución y pueden variar con el tráfico, el estado de los enlaces y las métricas.

### Prueba adicional de falla, aprobación y dataplane (h1 → h6)

En una prueba posterior, se desactivó el enlace `s3-s6` desde Mininet. NetOps AI detectó la anomalía, envió una alerta a Telegram y reportó la recuperación cuando el enlace volvió a activarse. Hermes realizó un diagnóstico multi-fuente, evaluó las políticas y solicitó aprobación humana antes de aplicar el cambio.

Tras la aprobación explícita del administrador, Hermes aplicó el algoritmo `ml` para el par `h1 → h6`. La herramienta reportó `executed: true`, ruta `s1 → s3 → s6`, 19 reglas OpenFlow actualizadas y `openflow_rules_verified: true`. Su verificación automatizada informó `connectivity_ok: false`, porque no ejecutó una comprobación efectiva del dataplane en ese flujo.

La conectividad de extremo a extremo se comprobó después directamente desde la consola de Mininet:

~~~text
mininet> h1 ping -c 5 h6
5 packets transmitted, 5 received, 0% packet loss
rtt min/avg/max/mdev = 42.970/47.846/57.497/5.000 ms
~~~

Esta prueba confirma conectividad real entre `h1` y `h6` después de aplicar ML. La comprobación manual no debe presentarse como si el campo automatizado `connectivity_ok` hubiera cambiado a `true`. La prueba corresponde a `h1 → h6` y no reemplaza la validación independiente de `h1 → h14`.


---

## 11. Registros y trazabilidad

- **logs/audit.jsonl:** propuestas, operaciones bloqueadas, cambios aplicados, aprobador informado y resultados de verificación.
- **logs/monitor.jsonl:** eventos detectados por el monitor programado y resultados de alertas.
- **logs/cron.log:** salida estándar y errores del proceso invocado por cron.

Los registros son evidencia de ejecuciones anteriores, no una garantía de que la red conserve actualmente ese estado. Para conocer el estado actual deben ejecutarse nuevamente las herramientas de consulta.

---

## 12. Seguridad, limitaciones y consideraciones

- **Secretos:** nunca subir .env, tokens de Telegram, claves de API, contraseñas ni datos privados al repositorio.
- **Red de laboratorio:** Flask, Ryu REST y OpenFlow deben permanecer en una red controlada. No exponer las APIs de administración directamente a Internet.
- **Autorización:** la Skill instruye al agente a esperar aprobación explícita. La bandera --approved no autentica por sí sola al usuario; la autorización conversacional y las restricciones de acceso del agente deben protegerse en la configuración de Hermes.
- **Dataplane vs. control-plane:** openflow_rules_verified confirma la presencia de reglas consultadas en Ryu. La prueba de ping real requiere SSH hacia Mininet y ejecución dentro del host Mininet. Si no se ejecuta ping, connectivity_ok queda en false y control_plane_ok permite identificar por separado la verificación de reglas.
- **ARP:** si no está disponible la consulta directa en el host, la herramienta puede presentar el modelo ARP estático definido por la topología; debe identificarse como tal y no como una lectura dinámica.
- **SSH:** la integración de conectividad utiliza SSH hacia Mininet. En un despliegue fuera del laboratorio deben configurarse claves, usuarios y validación de host de forma segura.
- **Dependencias y datos:** algunos datos de entrenamiento y registros locales pueden no estar versionados. Para reproducir el entrenamiento se requiere disponer del dataset correspondiente y de dependencias compatibles.
- **Entorno académico:** este repositorio documenta un prototipo experimental. Antes de utilizarlo en producción se requieren controles adicionales de autenticación, autorización, gestión de secretos, pruebas de resiliencia y endurecimiento de servicios.

---

## 13. Referencias internas

- Microproyecto 2026-2 — Opción 1: NetOps AI, Universidad del Cauca.
- Matriz de pruebas: **docs/06_pruebas_y_evidencias.md**.
- Skill operativa: **skills/netops-sdn/SKILL.md**.
- Backend y topología: **base_sdn_kdn/**.
- Herramientas de operación: **tools/**.

---

**NetOps AI — observar, diagnosticar, proponer y remediar con supervisión humana.**
