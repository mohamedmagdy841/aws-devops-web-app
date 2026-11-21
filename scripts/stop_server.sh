#!/usr/bin/env bash
set -e

CONTAINER_NAME="fastapi-app"

echo "Checking for running container '${CONTAINER_NAME}'..."
if [ "$(docker ps -q -f name=^/${CONTAINER_NAME}$)" ]; then
    echo "Stopping container '${CONTAINER_NAME}'..."
    docker stop "${CONTAINER_NAME}" || true
fi

if [ "$(docker ps -aq -f name=^/${CONTAINER_NAME}$)" ]; then
    echo "Removing container '${CONTAINER_NAME}'..."
    docker rm -f "${CONTAINER_NAME}" || true
fi

echo "Application stop phase completed."
