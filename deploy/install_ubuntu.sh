#!/usr/bin/env bash
set -euo pipefail

sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
fi

echo "Telepites kesz! Teszteles: .venv/bin/python -O main.py --demo"
