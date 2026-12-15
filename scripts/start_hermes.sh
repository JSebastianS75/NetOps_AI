#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${HOME}/.hermes/.env"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ ! -f "$ENV_FILE" ]; then
  echo "ERROR: No existe $ENV_FILE con las credenciales."
  exit 1
fi

rm -f "${HOME}/.hermes/gateway/restart_loop.json" "${HOME}/.hermes/gateway/lifecycle_notice_loop.json"

sudo docker rm -f hermes-netops 2>/dev/null || true
sudo docker run -d \
  --name hermes-netops \
  --restart unless-stopped \
  --network host \
  --env-file "$ENV_FILE" \
  -e HERMES_UID="$(id -u)" \
  -e HERMES_GID="$(id -g)" \
  -e NETOPS_AUDIT_LOG=/opt/NetOps_AI/logs/audit.jsonl \
  -v "${HOME}/.hermes:/opt/data" \
  -v "${PROJECT_DIR}:/opt/NetOps_AI" \
  nousresearch/hermes-agent:stable \
  sleep infinity

echo "Contenedor hermes-netops iniciado."
