#!/usr/bin/env bash
set -e
echo "Running database migrations..."
cd /opt/fastapi-web-app
alembic upgrade head || true

echo "Starting FastAPI server..."
systemctl start fastapi-app || true

