#!/usr/bin/env bash
# Local demonstration of:
#   1. Baseline healthy release (v1.0.0) running via Docker Compose
#   2. Faulty rollout (v1.1.0 with SIMULATE_FAILURE=true -> HTTP 503)
#   3. Automated health-check failure detection + automatic rollback to v1.0.0
#   4. Post-rollback health verification

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

APP_PORT="${APP_PORT:-8080}"
CONTAINER_NAME="${CONTAINER_NAME:-cicd-rollout-local}"
IMAGE_BASE="cicd-validation-rollout-api"
GOOD_IMAGE="${IMAGE_BASE}:v1.0.0"
BAD_IMAGE="${IMAGE_BASE}:v1.1.0-faulty"
REPORT_FILE="${REPO_ROOT}/rollout-report-local.json"
CLEANUP_ON_EXIT="${CLEANUP_ON_EXIT:-true}"

if [[ "${1:-}" == "--keep" ]]; then
  CLEANUP_ON_EXIT="false"
fi

cleanup() {
  if [[ "${CLEANUP_ON_EXIT}" == "true" ]]; then
    echo ""
    echo "[CLEANUP] Stopping local demo container '${CONTAINER_NAME}'..."
    docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
  else
    echo ""
    echo "[INFO] --keep set: leaving recovered container '${CONTAINER_NAME}' running on port ${APP_PORT}."
    echo "[INFO] Stop later with: docker rm -f ${CONTAINER_NAME}"
  fi
}
trap cleanup EXIT

cd "${REPO_ROOT}"

echo "======================================================================"
echo " Local CI/CD Rollout & Automated Rollback Demo"
echo "======================================================================"
echo "Port           : ${APP_PORT}"
echo "Container Name : ${CONTAINER_NAME}"
echo "Good Image     : ${GOOD_IMAGE}"
echo "Faulty Image   : ${BAD_IMAGE}"
echo ""

echo "Step 1/5: Building baseline image (${GOOD_IMAGE}) and candidate image (${BAD_IMAGE})..."
docker build \
  --file app/Dockerfile \
  --build-arg APP_VERSION="v1.0.0" \
  --build-arg APP_ENV="local-stage" \
  --build-arg COMMIT_SHA="good100" \
  --build-arg BUILD_NUMBER="100" \
  --tag "${GOOD_IMAGE}" \
  app/

docker build \
  --file app/Dockerfile \
  --build-arg APP_VERSION="v1.1.0-faulty" \
  --build-arg APP_ENV="local-stage" \
  --build-arg COMMIT_SHA="bad110f" \
  --build-arg BUILD_NUMBER="110" \
  --tag "${BAD_IMAGE}" \
  app/

echo ""
echo "Step 2/5: Starting baseline healthy release (${GOOD_IMAGE}) with docker-compose.local.yml..."
docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
APP_IMAGE="${GOOD_IMAGE}" \
APP_VERSION="v1.0.0" \
APP_ENV="local-stage" \
APP_PORT="${APP_PORT}" \
CONTAINER_NAME="${CONTAINER_NAME}" \
SIMULATE_FAILURE="false" \
docker compose -f docker-compose.local.yml up -d --no-build

python3 scripts/verify_and_rollback.py \
  --health-url "http://127.0.0.1:${APP_PORT}/api/v1/health" \
  --target-image "${GOOD_IMAGE}" \
  --container-name "${CONTAINER_NAME}" \
  --host-port "${APP_PORT}" \
  --app-env "local-stage" \
  --retries 8 \
  --interval 1 \
  --initial-delay 1

echo ""
echo "Baseline /api/v1/info response:"
python3 -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:${APP_PORT}/api/v1/info').read().decode())"

echo ""
echo "Step 3/5: Simulating faulty rollout (${BAD_IMAGE} with SIMULATE_FAILURE=true)..."
docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
docker run -d \
  --name "${CONTAINER_NAME}" \
  -p "${APP_PORT}:8080" \
  -e APP_NAME="cicd-validation-rollout-api" \
  -e APP_VERSION="v1.1.0-faulty" \
  -e APP_ENV="local-stage" \
  -e COMMIT_SHA="bad110f" \
  -e BUILD_NUMBER="110" \
  -e SIMULATE_FAILURE="true" \
  "${BAD_IMAGE}" >/dev/null

echo ""
echo "Step 4/5: Running automated health verifier + rollback controller..."
set +e
python3 scripts/verify_and_rollback.py \
  --health-url "http://127.0.0.1:${APP_PORT}/api/v1/health" \
  --target-image "${BAD_IMAGE}" \
  --previous-image "${GOOD_IMAGE}" \
  --container-name "${CONTAINER_NAME}" \
  --host-port "${APP_PORT}" \
  --app-port 8080 \
  --app-env "local-stage" \
  --retries 4 \
  --interval 1 \
  --timeout 2 \
  --initial-delay 1 \
  --report-path "${REPORT_FILE}"
VERIFY_RC=$?
set -e

if [[ "${VERIFY_RC}" -ne 1 ]]; then
  echo "[ERROR] Expected exit code 1 (ROLLED_BACK), got ${VERIFY_RC}"
  exit 1
fi

echo ""
echo "Step 5/5: Confirming recovered service state on http://127.0.0.1:${APP_PORT}..."
echo "Recovered /api/v1/health:"
python3 -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:${APP_PORT}/api/v1/health').read().decode())"
echo "Recovered /api/v1/info:"
python3 -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:${APP_PORT}/api/v1/info').read().decode())"
echo "Report saved to: ${REPORT_FILE}"
echo "Demo completed: faulty rollout detected and automatically rolled back to ${GOOD_IMAGE}."
