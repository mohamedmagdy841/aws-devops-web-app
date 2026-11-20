#!/usr/bin/env bash
set -e
echo "Installing application dependencies..."
cd /opt/fastapi-web-app
if [ -f requirements.txt ]; then
    python3 -m pip install -r requirements.txt
fi

