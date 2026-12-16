#!/usr/bin/env python3
"""Monitoreo cada 5 min con deduplicación y alertas proactivas a Telegram."""
import argparse, fcntl, hashlib, http.client, json, os, socket, ssl, sys, time, urllib.parse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "tools"))
from monitoring_tools import get_network_metrics  # noqa: E402

STATE_FILE = BASE_DIR / "logs" / "monitor_state.json"
LOG_FILE = BASE_DIR / "logs" / "monitor.jsonl"
REMIND_SECONDS = 1800
TELEGRAM_FALLBACK_IPS = ["149.154.167.220", "149.154.167.99", "149.154.167.50"]

class DirectTelegramHTTPS(http.client.HTTPSConnection):
    def __init__(self, target_ip: str, timeout: int = 8):
        super().__init__("api.telegram.org", 443, timeout=timeout, context=ssl.create_default_context())
        self.target_ip = target_ip

    def connect(self):
        sock = socket.create_connection((self.target_ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname="api.telegram.org")

def load_env():
    for candidate in (Path.home() / ".hermes" / ".env", Path("/opt/data/.env")):
        if candidate.is_file():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

def send_telegram(text: str) -> dict:
    load_env()
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_HOME_CHANNEL", "")
    if not token or not chat_id:
        return {"sent": False, "error": "Faltan credenciales de Telegram en .env"}

    ips = []
    try:
        for res in socket.getaddrinfo("api.telegram.org", 443, socket.AF_INET, socket.SOCK_STREAM):
            ip = res[4][0]
            if ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    for fb in TELEGRAM_FALLBACK_IPS:
        if fb not in ips:
            ips.append(fb)

    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Host": "api.telegram.org"}
    last_err = "Sin IPs IPv4 disponibles"
    for ip in ips:
        conn = None
        try:
            conn = DirectTelegramHTTPS(ip, timeout=8)
            conn.request("POST", f"/bot{token}/sendMessage", body=body, headers=headers)
            resp = conn.getresponse()
            resp.read()
            if resp.status == 200:
                return {"sent": True, "via_ip": ip}
            last_err = f"HTTP {resp.status} via {ip}"
        except Exception as exc:
            last_err = f"{ip}: {exc}"
        finally:
            if conn:
                conn.close()
    return {"sent": False, "error": last_err}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--test-alert", action="store_true")
    p.add_argument("--pretty", action="store_true")
    args = p.parse_args()

    BASE_DIR.joinpath("logs").mkdir(parents=True, exist_ok=True)
    _lk = open("/tmp/netops_monitor.lock", "w")
    fcntl.flock(_lk, fcntl.LOCK_EX)
    metrics = get_network_metrics()
    now = time.time()
    ts = metrics["timestamp"]

    if args.test_alert:
        msg = (
            f"[PRUEBA NETOPS AI] {ts}\n"
            f"Supervisión activa cada 5 min en NSFNET.\n"
            f"Ryu: {metrics['controller_status']} ({metrics['switches_online']}/14 switches) | "
            f"Algoritmo: {metrics['active_algorithm']} | Salud: {metrics['overall_health']}"
        )
        res = send_telegram(msg)
        print(json.dumps({"event": "test_alert", "telegram": res}, indent=2 if args.pretty else None))
        return

    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.is_file() else {}
    alerts = metrics.get("alerts", [])
    sig = hashlib.sha256("|".join(sorted(alerts)).encode("utf-8")).hexdigest()[:16] if alerts else ""
    action, tg_res = "none", None

    if alerts:
        if sig != state.get("active_sig", "") or (now - float(state.get("last_sent_ts", 0))) >= REMIND_SECONDS:
            detalle = "\n".join(f"- {a}" for a in alerts)
            msg = (
                f"🚨 ALERTA NETOPS AI ({ts})\n"
                f"Anomalía detectada en la red SDN NSFNET:\n{detalle}\n\n"
                f"Algoritmo activo: {metrics.get('active_algorithm')}\n"
                f"Responde aquí para diagnosticar y evaluar una ruta alternativa."
            )
            tg_res = send_telegram(msg)
            state = {"active_sig": sig, "last_sent_ts": now, "alerts": alerts}
            action = "alert_sent"
        else:
            action = "alert_suppressed_duplicate"
    elif state.get("active_sig"):
        tg_res = send_telegram(
            f"✅ RECUPERACIÓN NETOPS AI ({ts})\n"
            f"La red SDN NSFNET volvió a estado normal ({metrics['switches_online']}/14 switches)."
        )
        state, action = {}, "recovery_sent"

    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    record = {"timestamp": ts, "health": metrics["overall_health"], "action": action, "alerts": alerts, "telegram": tg_res}
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(json.dumps(record, indent=2 if args.pretty else None, ensure_ascii=False))

if __name__ == "__main__":
    main()
