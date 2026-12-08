#!/usr/bin/env bash
# Runs ON the EC2 server (as root) when the deploy branch has a new commit.
# Builds the image from /opt/scamcheck, swaps the app container, rolls back if
# the new version is unhealthy, and (re)starts Caddy for HTTPS.
set -euo pipefail

ENV_FILE=/etc/scamcheck.env
REPO_DIR=/opt/scamcheck
NETWORK=scamcheck
APP=scamcheck-app
CADDY=scamcheck-caddy
CADDY_IMAGE=caddy:2.8.4

# shellcheck disable=SC1090
source "$ENV_FILE"
cd "$REPO_DIR"
COMMIT=$(git rev-parse --short HEAD)
log() { echo "[deploy $(date -u +%H:%M:%S) $COMMIT] $*"; }

imds() {
  local token
  token=$(curl -s -X PUT http://169.254.169.254/latest/api/token \
    -H "X-aws-ec2-metadata-token-ttl-seconds: 60")
  curl -s -H "X-aws-ec2-metadata-token: $token" "http://169.254.169.254/latest/meta-data/$1"
}

log "building image"
docker build -t "scamcheck:$COMMIT" -t scamcheck:latest .

docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK"

PREVIOUS=$(docker inspect --format '{{.Config.Image}}' "$APP" 2>/dev/null || true)

start_app() {
  docker rm -f "$APP" >/dev/null 2>&1 || true
  docker run -d --name "$APP" --network "$NETWORK" --restart unless-stopped \
    --env-file "$ENV_FILE" \
    -p 127.0.0.1:8000:8000 \
    -v scamcheck-model:/app/model \
    --log-driver awslogs \
    --log-opt "awslogs-region=$AWS_REGION" \
    --log-opt "awslogs-group=$LOG_GROUP" \
    --log-opt "awslogs-stream=app-${1//:/-}" \
    "$1" >/dev/null
}

healthy() {
  for _ in $(seq 1 45); do
    if curl -fs http://127.0.0.1:8000/api/health | grep -q '"model_loaded":true'; then
      return 0
    fi
    sleep 4
  done
  return 1
}

log "starting scamcheck:$COMMIT"
start_app "scamcheck:$COMMIT"
if healthy; then
  log "healthy"
else
  log "NEW VERSION UNHEALTHY; last log lines:"
  docker logs --tail 40 "$APP" 2>&1 || true
  if [ -n "$PREVIOUS" ] && [ "$PREVIOUS" != "scamcheck:$COMMIT" ]; then
    log "rolling back to $PREVIOUS"
    start_app "$PREVIOUS"
  fi
  exit 1
fi

PUBLIC_IP=$(imds public-ipv4)
SITE_HOST="${PUBLIC_IP//./-}.sslip.io"
log "starting Caddy for https://$SITE_HOST"
docker rm -f "$CADDY" >/dev/null 2>&1 || true
docker run -d --name "$CADDY" --network "$NETWORK" --restart unless-stopped \
  -p 80:80 -p 443:443 \
  -e "SITE_HOST=$SITE_HOST" -e "PUBLIC_IP=$PUBLIC_IP" \
  -v "$REPO_DIR/deploy/Caddyfile:/etc/caddy/Caddyfile:ro" \
  -v caddy-data:/data -v caddy-config:/config \
  "$CADDY_IMAGE" >/dev/null

docker image prune -f >/dev/null
log "done: https://$SITE_HOST (fallback http://$PUBLIC_IP)"
