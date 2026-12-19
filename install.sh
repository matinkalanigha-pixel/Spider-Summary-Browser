#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
mkdir -p "$HOME/.mozilla/native-messaging-hosts" "$HOME/.local/share/nexus-spider"
HOST="$HOME/.local/share/nexus-spider/nexus_spider_host.py"
install -m 755 native_host/host.py "$HOST"
cat > "$HOME/.mozilla/native-messaging-hosts/com.nexus_spider.bridge.json" <<EOF
{"name":"com.nexus_spider.bridge","description":"NEXUS SPIDER local page bridge","path":"$HOST","type":"stdio","allowed_extensions":["nexus-spider@example.local"]}
EOF
chmod 644 "$HOME/.mozilla/native-messaging-hosts/com.nexus_spider.bridge.json"
chmod +x run.sh install.sh
printf '\nInstallation complete.\n1) In Firefox, open about:debugging#/runtime/this-firefox.\n2) Select Load Temporary Add-on and choose extension/manifest.json.\n3) Open a website tab, then launch NEXUS SPIDER with: ./run.sh\n'
