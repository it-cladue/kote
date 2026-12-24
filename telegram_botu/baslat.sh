#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if grep -q "BURAYA_BOT_TOKEN\|BURAYA_GUCLU_ADMIN_SIFRESI" config.txt; then
  echo "HATA: Once config.txt icindeki TOKEN ve PASSWORD alanlarini doldurun."
  exit 1
fi

mkdir -p images backups complaints/images screenshots
python3 -m pip install -q -r requirements.txt

# Panelden "yeniden baslat" / token degisikligi 75 koduyla cikar; dongu botu yeniden acar.
export KAMPANYA_YENIDEN_BASLAT=1
while true; do
  set +e
  python3 bot.py
  kod=$?
  set -e
  if [ "$kod" -eq 75 ]; then
    echo "[*] Yeniden baslatiliyor..."
    sleep 2
    continue
  fi
  exit "$kod"
done
