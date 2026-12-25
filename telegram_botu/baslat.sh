#!/usr/bin/env bash
# Linux baslatma betigi. Kendi sanal ortamini (.venv) kurar; sistem Python'una dokunmaz
# (Ubuntu 23.04+ "externally-managed-environment" kisitlamasina takilmaz).
set -euo pipefail
cd "$(dirname "$0")"

if grep -q "BURAYA_BOT_TOKEN" config.txt; then
  echo "HATA: Once config.txt icindeki TOKEN= satirina BotFather token'ini yazin."
  exit 1
fi

mkdir -p images backups complaints/images screenshots

if [ ! -x .venv/bin/python ]; then
  echo "[*] Sanal ortam kuruluyor (.venv)..."
  if ! python3 -m venv .venv; then
    echo "HATA: python3-venv eksik. Kurun: sudo apt install -y python3-venv   (sonra tekrar ./baslat.sh)"
    exit 1
  fi
fi
PY=".venv/bin/python"
"$PY" -m pip install -q --upgrade pip >/dev/null 2>&1 || true
"$PY" -m pip install -q -r requirements.txt

# Panelden "yeniden baslat" / token degisikligi 75 koduyla cikar; dongu botu yeniden acar.
export KAMPANYA_YENIDEN_BASLAT=1
while true; do
  set +e
  "$PY" bot.py
  kod=$?
  set -e
  if [ "$kod" -eq 75 ]; then
    echo "[*] Yeniden baslatiliyor..."
    sleep 2
    continue
  fi
  exit "$kod"
done
