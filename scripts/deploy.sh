#!/usr/bin/env bash
# ==============================================================================
# EC2 Application Deployment Script
# Fetches configuration, pulls the Docker image from ECR, runs migrations,
# and starts the FastAPI container.
# ==============================================================================
set -euo pipefail

CONTAINER_NAME="fastapi-app"
HOST_PORT="80"
CONTAINER_PORT="8000"
AWS_REGION="${AWS_REGION:-eu-north-1}"
ECR_REPO_NAME="${ECR_REPO_NAME:-devops-web-app}"

echo "=== Starting deployment for ${CONTAINER_NAME} ==="

# 1. Resolve Account ID & ECR Image URI
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
ECR_IMAGE="${1:-${ECR_REGISTRY}/${ECR_REPO_NAME}:latest}"

echo "ECR Image: ${ECR_IMAGE}"

# 2. Authenticate Docker with Amazon ECR
echo "Authenticating Docker with Amazon ECR..."
aws ecr get-login-password --region "${AWS_REGION}" | docker login --username AWS --password-stdin "${ECR_REGISTRY}"

# 3. Pull non-sensitive parameters and sensitive secrets into .env
echo "Fetching configuration from SSM Parameter Store and Secrets Manager..."
rm -f .env

aws ssm get-parameters-by-path \
  --path "/fastapi-app/" \
  --recursive \
  --with-decryption \
  --region "${AWS_REGION}" \
  --query "Parameters[*].[Name,Value]" \
  --output text | while IFS=$'\t' read -r name val; do
    echo "$(basename "$name")=$val" >> .env
done

aws secretsmanager get-secret-value \
  --secret-id "fastapi-app/secrets" \
  --region "${AWS_REGION}" \
  --query "SecretString" \
  --output text | python3 -c '
import sys, json
data = json.loads(sys.stdin.read())
for k, v in data.items():
    print(f"{k}={v}")
' >> .env

chmod 600 .env

# 4. Pull target image
echo "Pulling Docker image ${ECR_IMAGE}..."
docker pull "${ECR_IMAGE}"

# 5. Stop and remove existing container
echo "Stopping old container if present..."
docker stop "${CONTAINER_NAME}" 2>/dev/null || true
docker rm -f "${CONTAINER_NAME}" 2>/dev/null || true

# 6. Run database migrations against RDS
echo "Running Alembic database migrations..."
docker run --rm --env-file .env "${ECR_IMAGE}" alembic upgrade head

# 7. Start the container
echo "Starting container on port ${HOST_PORT}:${CONTAINER_PORT}..."
docker run -d \
  --name "${CONTAINER_NAME}" \
  --restart always \
  -p "${HOST_PORT}:${CONTAINER_PORT}" \
  --env-file .env \
  "${ECR_IMAGE}"

# 8. Clean up old images to prevent filling EC2 free-tier disk
docker image prune -af --filter "until=48h" || true

echo "=== Deployment finished successfully ==="
docker ps --filter "name=${CONTAINER_NAME}"

