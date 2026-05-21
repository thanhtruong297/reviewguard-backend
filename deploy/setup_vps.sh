#!/bin/bash
# ============================================================
# setup_vps.sh -- Cai dat moi truong ReviewGuard Backend
# Chay tren VPS Ubuntu voi quyen root:
#   bash /tmp/setup_vps.sh
# ============================================================

set -e  # Dung ngay neu co loi

APP_DIR="/opt/reviewguard/backend"
VENV_DIR="$APP_DIR/.venv"
DOMAIN="api.map5sao.vn"
APP_PORT=8000
SERVICE_USER="www-data"

echo "=== [1/8] Cap nhat he thong ==="
apt update -y && apt upgrade -y

echo "=== [2/8] Cai Python 3.11, pip, virtualenv ==="
apt install -y python3.11 python3.11-venv python3.11-dev python3-pip
update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1 || true

echo "=== [3/8] Cai nginx ==="
apt install -y nginx
systemctl enable nginx
systemctl start nginx

echo "=== [4/8] Tao thu muc ung dung ==="
mkdir -p "$APP_DIR"
chown -R "$SERVICE_USER":"$SERVICE_USER" /opt/reviewguard

echo "=== [5/8] Tao virtualenv va cai requirements ==="
python3.11 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --upgrade pip

if [ -f "$APP_DIR/requirements.txt" ]; then
    "$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt"
    echo "requirements.txt da cai xong."
else
    echo "WARN: Chua tim thay requirements.txt tai $APP_DIR -- chay lai sau khi upload code."
fi

echo "=== [6/8] Tao systemd service cho uvicorn ==="
cat > /etc/systemd/system/reviewguard.service <<EOF
[Unit]
Description=ReviewGuard FastAPI Backend
After=network.target

[Service]
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$VENV_DIR/bin/uvicorn main:app --host 127.0.0.1 --port $APP_PORT --workers 2
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable reviewguard
echo "Service reviewguard da dang ky. Khoi dong sau khi upload code: systemctl start reviewguard"

echo "=== [7/8] Cau hinh nginx reverse proxy cho $DOMAIN ==="
cat > /etc/nginx/sites-available/reviewguard <<EOF
server {
    listen 80;
    server_name $DOMAIN;

    location / {
        proxy_pass http://127.0.0.1:$APP_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 60s;
        proxy_connect_timeout 10s;
    }
}
EOF

ln -sf /etc/nginx/sites-available/reviewguard /etc/nginx/sites-enabled/reviewguard
rm -f /etc/nginx/sites-enabled/default

nginx -t && systemctl reload nginx
echo "nginx da cau hinh cho $DOMAIN"

echo "=== [8/8] Cai certbot + Let'\''s Encrypt cho $DOMAIN ==="
apt install -y certbot python3-certbot-nginx

echo ""
echo "--------------------------------------------------------------"
echo "QUAN TRONG: Dam bao DNS cua $DOMAIN da tro ve IP VPS nay!"
echo "Sau do chay lenh sau de cap SSL:"
echo ""
echo "  certbot --nginx -d $DOMAIN --non-interactive --agree-tos -m admin@map5sao.vn"
echo ""
certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m admin@map5sao.vn || \
    echo "WARN: certbot that bai -- kiem tra DNS va chay lai thu cong."
echo "--------------------------------------------------------------"

echo ""
echo "============================================================"
echo "Setup hoan tat!"
echo ""
echo "Cac buoc tiep theo:"
echo "  1. Upload code len $APP_DIR  (dung upload.ps1 tren Windows)"
echo "  2. Tao file .env tai $APP_DIR/.env  (dien tay hoac sftp)"
echo "  3. Tao file firebase-service-account.json  (upload rieng qua sftp)"
echo "  4. Cai lai requirements:  $VENV_DIR/bin/pip install -r $APP_DIR/requirements.txt"
echo "  5. Khoi dong service:     systemctl start reviewguard"
echo "  6. Kiem tra log:          journalctl -u reviewguard -f"
echo "============================================================"
