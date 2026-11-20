#!/usr/bin/env bash
set -e
echo "Stopping any existing FastAPI server..."
systemctl stop fastapi-app || true
docker stop fastapi-app || true

