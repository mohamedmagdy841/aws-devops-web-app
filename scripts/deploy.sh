#!/usr/bin/env bash
# ==============================================================================
# EC2 Deployment Script — called by GitHub Actions via SSM Run Command.
# Expects IMAGE_URI env var (set by the workflow before invoking this script).
# ==============================================================================
set -euo pipefail

CONTAINER_NAME="fastapi-app"
HOST_PORT="${HOST_PORT:-8000}"
CONTAINER_PORT="8000"
RUN_MIGRATIONS="${RUN_MIGRATIONS:-true}"
AWS_REGION="${AWS_REGION:-eu-north-1}"
ECR_REPO_NAME="${ECR_REPO_NAME:-devops-web-app}"

echo "=== Starting deployment ==="

# 1. Resolve image URI and ECR registry
if [ -z "${IMAGE_URI:-}" ]; then
  ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
  ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
  IMAGE_URI="${ECR_REGISTRY}/${ECR_REPO_NAME}:${IMAGE_TAG:-latest}"
fi
ECR_REGISTRY=$(echo "$IMAGE_URI" | cut -d'/' -f1)

echo "Image: ${IMAGE_URI}"

# 2. Authenticate Docker with ECR using the EC2 instance role
aws ecr get-login-password --region "${AWS_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_REGISTRY}"

# 3. Fetch config atomically — write to temp file first to avoid
#    destroying the existing .env if retrieval fails mid-way
ENV_TMP=$(mktemp)
trap 'rm -f "$ENV_TMP"' EXIT

aws ssm get-parameters-by-path \
  --path "/fastapi-app/" --recursive --with-decryption \
  --region "${AWS_REGION}" \
  --query "Parameters[*].[Name,Value]" --output text \
  | while IFS=$'\t' read -r name val; do
      echo "$(basename "$name")=$val" >> "$ENV_TMP"
    done

SECRET_JSON=$(aws secretsmanager get-secret-value \
  --secret-id "fastapi-app/secrets" --region "${AWS_REGION}" \
  --query "SecretString" --output text)
python3 -c \
  "import sys, json; [print(f'{k}={v}') for k, v in json.loads(sys.argv[1]).items()]" \
  "$SECRET_JSON" >> "$ENV_TMP"

chmod 600 "$ENV_TMP"
mv "$ENV_TMP" /root/.env

# 4. Pull the new image
echo "Pulling image..."
docker pull "${IMAGE_URI}"

# 5. Replace the running container (rm -f stops and removes in one step)
docker rm -f "${CONTAINER_NAME}" 2>/dev/null || true

# 6. Run database migrations (optional, skip if running across multiple ASG instances)
if [ "$RUN_MIGRATIONS" = "true" ]; then
  echo "Running migrations..."
  docker run --rm --env-file /root/.env "${IMAGE_URI}" alembic upgrade head
else
  echo "Skipping migrations (RUN_MIGRATIONS=$RUN_MIGRATIONS)..."
fi

# 7. Start the new container
echo "Starting container..."
docker run -d \
  --name "${CONTAINER_NAME}" \
  --restart always \
  -p "${HOST_PORT}:${CONTAINER_PORT}" \
  --env-file /root/.env \
  "${IMAGE_URI}"

# 8. Health check — hits /api/health and verifies status == "ok" (checks app + DB)
echo "Waiting for application to become healthy..."
for i in $(seq 1 12); do
  RESPONSE=$(curl -sf "http://localhost:${HOST_PORT}/api/health" 2>/dev/null || true)
  STATUS=$(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status',''))" 2>/dev/null || true)
  if [ "$STATUS" = "ok" ]; then
    echo "Health check passed (attempt ${i}): $RESPONSE"
    break
  fi
  if [ "${i}" -eq 12 ]; then
    echo "ERROR: Health check failed after 60s. Last response: $RESPONSE"
    docker logs "${CONTAINER_NAME}" --tail 50
    exit 1
  fi
  sleep 5
done

# 9. Prune old images to preserve disk space
docker image prune -af --filter "until=48h" || true

echo "=== Deployment finished: ${IMAGE_URI} ==="
