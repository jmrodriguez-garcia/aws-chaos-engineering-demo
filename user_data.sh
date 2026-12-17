#!/bin/bash
# Small web server with python3 (already in Amazon Linux 2023),
# so the instance is ready a few seconds after booting.

TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
md() { curl -s -H "X-aws-ec2-metadata-token: $TOKEN" "http://169.254.169.254/latest/meta-data/$1"; }

mkdir -p /opt/app
cat > /opt/app/env <<EOF
INSTANCE_ID=$(md instance-id)
AZ=$(md placement/availability-zone)
PRIVATE_IP=$(md local-ipv4)
EOF

cat > /opt/app/server.py <<'EOF'
import json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

INFO = {
    "instance": os.environ["INSTANCE_ID"],
    "az": os.environ["AZ"],
    "ip": os.environ["PRIVATE_IP"],
}
STARTED = time.time()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.endswith("/health"):
            body = b"ok"
            ctype = "text/plain"
        else:
            data = dict(INFO, uptime=int(time.time() - STARTED))
            body = json.dumps(data).encode()
            ctype = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

ThreadingHTTPServer(("", 80), Handler).serve_forever()
EOF

cat > /etc/systemd/system/app.service <<'EOF'
[Unit]
Description=chaos-demo app
After=network-online.target

[Service]
EnvironmentFile=/opt/app/env
ExecStart=/usr/bin/python3 /opt/app/server.py
Restart=always

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now app
