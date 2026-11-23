#!/usr/bin/env bash
# deploy/ec2_setup.sh  -  the team's shared copy of the Latent Risk Auditor on an Ubuntu 24.04 server
# (AWS EC2 t3.small: 2 CPUs, 2 GB). Run once as the ubuntu user, after the secrets were copied to
# ~/.lra_secrets/ (deploy/ec2_deploy.py does both). Safe to run again: every step checks first.
#
#   1. 4 GB of swap: 2 GB of memory is tight while an audit runs
#   2. Python, the libraries, Caddy (it gives the https link)
#   3. the app and its data from the private Hugging Face store (inD left out)
#   4. the logins: the password, the Kaggle token, the Hugging Face read token (/etc/lra.env, root
#      only), and the Colab login for the GPU detector (the ubuntu user's keyring file)
#   5. the app as a service that starts with the server and restarts if it stops
#   6. Caddy in front: https://<address>.sslip.io, and plain http on the address as a fallback
set -euo pipefail
APP=/home/ubuntu/fyp
VENV=/home/ubuntu/venv
SECRETS=/home/ubuntu/.lra_secrets
BUNDLE=${BUNDLE_REPO:-bukhari-hamzamukhtar/lra-bundle}
IP=$(curl -s --max-time 5 https://checkip.amazonaws.com || hostname -I | awk '{print $1}')
HOSTNAME_SSLIP="$(echo "$IP" | tr . -).sslip.io"

sudo timedatectl set-timezone Asia/Karachi    # verdict times in the team's own clock

echo "== 1. swap"
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "== 2. software"
sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv python3-pip libgl1 libglib2.0-0 ffmpeg caddy >/dev/null
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu
"$VENV/bin/pip" install -q "numpy>=2.0" "scipy>=1.13" "pandas>=2.2" "matplotlib>=3.9" "fastapi>=0.110" "uvicorn>=0.29" \
  "pillow>=10.0" "ultralytics>=8.3" "lap>=0.5.12" "huggingface_hub>=0.30" "google-colab-cli==0.8.0" keyrings.alt kaggle \
  "scikit-learn>=1.4" six                   # six: the kaggle 2.2.5 command needs it and does not ask for it

echo "== 3. the logins"
sudo install -m 600 -o root -g root "$SECRETS/lra.env" /etc/lra.env
if [ -s "$SECRETS/colab_token.json" ]; then
  PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring "$VENV/bin/python" - "$SECRETS/colab_token.json" <<'EOF'
import sys, keyring
keyring.set_password("google-colab-cli", "oauth_token", open(sys.argv[1]).read().strip())
print("Colab login stored")
EOF
fi

echo "== 4. the app and its data"
HF_TOKEN=$(sudo sed -n 's/^HF_TOKEN=//p' /etc/lra.env) "$VENV/bin/python" - "$BUNDLE" "$APP" <<'EOF'
import os, sys
from huggingface_hub import snapshot_download
snapshot_download(sys.argv[1], repo_type="dataset", token=os.environ["HF_TOKEN"], local_dir=sys.argv[2])
print("app and data in", sys.argv[2])
EOF
# the team's saved work, when this server is a rebuild (webapp/persist.py)
sudo bash -c 'set -a; . /etc/lra.env; set +a; cd /home/ubuntu/fyp && sudo -u ubuntu env HF_WRITE_TOKEN="$HF_WRITE_TOKEN" STATE_REPO="$STATE_REPO" /home/ubuntu/venv/bin/python -c "import sys; sys.path.insert(0, \"webapp\"); import persist; print(\"put back\", persist.restore(), \"files of the team work\")"'
rm -rf "$SECRETS"

echo "== 5. the service"
sudo tee /etc/systemd/system/lra.service >/dev/null <<EOF
[Unit]
Description=Latent Risk Auditor, the team's shared copy
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=$APP
EnvironmentFile=/etc/lra.env
Environment=PATH=$VENV/bin:/usr/local/bin:/usr/bin:/bin
Environment=PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring
Environment=PYTHONUNBUFFERED=1
ExecStart=$VENV/bin/python -X utf8 $APP/webapp/server.py --team --host 127.0.0.1 --port 8050 --no-browser --no-build
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now lra.service
sudo systemctl restart lra.service

echo "== 6. the link"
sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
$HOSTNAME_SSLIP {
	reverse_proxy 127.0.0.1:8050
}
http://$IP {
	reverse_proxy 127.0.0.1:8050
}
EOF
sudo systemctl reload caddy || sudo systemctl restart caddy

for i in $(seq 1 60); do curl -s -o /dev/null http://127.0.0.1:8050/login && break; sleep 2; done
echo "app answers: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8050/login)"
echo "LINK https://$HOSTNAME_SSLIP"
echo "FALLBACK http://$IP"
