#!/usr/bin/env bash
set -euo pipefail

AUTH_USER="${1:-admin}"
AUTH_PASS="${2:-}"

if [ -z "$AUTH_PASS" ]; then
  echo "Hasznalat: sudo ./deploy/setup_nginx_auth.sh <felhasznalo> <jelszo>"
  exit 1
fi

apt-get update -y
apt-get install -y nginx apache2-utils

htpasswd -bc /etc/nginx/.htpasswd "$AUTH_USER" "$AUTH_PASS"

cat <<'EOF' > /etc/nginx/sites-available/crypto-hf-bot
server {
    listen 80;
    server_name _;

    auth_basic "Crypto HF Bot Dashboard";
    auth_basic_user_file /etc/nginx/.htpasswd;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
EOF

ln -sf /etc/nginx/sites-available/crypto-hf-bot /etc/nginx/sites-enabled/crypto-hf-bot
rm -f /etc/nginx/sites-enabled/default

nginx -t
systemctl enable --now nginx
systemctl reload nginx

echo "Nginx + Basic Auth kesz! Eleres: http://<szerver-ip>/ (felhasznalo: $AUTH_USER)"
