"""The nginx container that gives every public app its own address."""

import logging
import threading
import time
from string import Template

from ..config import settings
from ..database import database
from .docker import container_state, docker

log = logging.getLogger(__name__)
NAME = "cheesecake-proxy"
SETTLE_SECONDS = 1
_lock = threading.Lock()

_CONFIG = Template("""\
# Written by Cheesecake. Changes here are overwritten.
worker_processes 1;
error_log /dev/stderr warn;
pid /tmp/proxy.pid;
events { worker_connections 1024; }
http {
  access_log off;
  server_tokens off;
  default_type text/html;
  client_max_body_size 0;
  server_names_hash_bucket_size 128;
  map $$http_upgrade $$connection_upgrade { default upgrade; '' ''; }
  proxy_http_version 1.1;
  proxy_buffering off;
  proxy_request_buffering off;
  proxy_read_timeout 1h;
  proxy_set_header Host $$host;
  proxy_set_header Upgrade $$http_upgrade;
  proxy_set_header Connection $$connection_upgrade;
  proxy_set_header X-Forwarded-Proto https;
  proxy_set_header X-Forwarded-Host $$host;
  proxy_set_header X-Forwarded-For $$http_cf_connecting_ip;
  proxy_set_header X-Real-IP $$http_cf_connecting_ip;
  server {
    listen 127.0.0.1:$port default_server;
    location / { return 404 "<h1>Nothing here</h1><p>No public app uses this address.</p>"; }
  }
$sites}
""")

_SITE = Template("""\
  server {
    listen 127.0.0.1:$port;
    server_name $host;
    location / { proxy_pass http://$target; error_page 502 504 = @down; }
    location @down { return 503 "<h1>$title</h1><p>Try again in a minute.</p>"; }
  }
""")


def public_url(app: str, public: bool) -> str | None:
    return f"https://{app}.{settings.domain}" if settings.domain and public else None


def render_config(apps: list[tuple[str, int]]) -> str:
    """apps: names and the ports they listen on."""
    sites = [
        (f"{n}.{settings.domain}", f"127.0.0.1:{p}", "This app is not running") for n, p in apps
    ]
    if settings.portal_host:
        portal = f"{settings.local_address}:{settings.port}"
        sites = [s for s in sites if s[0] != settings.portal_host]
        sites.insert(0, (settings.portal_host, portal, "Cheesecake is restarting"))
    port = settings.proxy_port
    blocks = (_SITE.substitute(port=port, host=h, target=t, title=m) for h, t, m in sites)
    return _CONFIG.substitute(port=port, sites="".join(blocks))


def sync_proxy() -> str | None:
    """Point the proxy at the current public apps. Returns an error message, or None."""
    with _lock:
        if not settings.domain:
            docker("rm", "-f", NAME)
            return None
        with database() as db:
            rows = db.execute(
                "SELECT name, host_port FROM apps WHERE public=1 AND current IS NOT NULL "
                "UNION ALL SELECT p.app||'-preview', p.host_port FROM previews p "
                "JOIN apps a ON a.name=p.app WHERE a.public=1 ORDER BY 1"
            ).fetchall()
        folder = settings.data / "proxy"
        folder.mkdir(exist_ok=True)
        config = render_config([(row["name"], row["host_port"]) for row in rows])
        (folder / "nginx.conf").write_text(config)

        command = ["nginx", "-c", "/etc/cheesecake/nginx.conf"]
        if (
            container_state(NAME)[0] == "running"
            and docker("exec", NAME, *command, "-s", "reload").returncode == 0
        ):
            time.sleep(SETTLE_SECONDS)  # the old worker can answer for a moment after a reload
            return None
        docker("rm", "-f", NAME)
        started = docker(
            "run", "-d", "--name", NAME, "--restart", "unless-stopped", "--network", "host",
            "--memory", "128m", "--log-opt", "max-size=5m",
            "-v", f"{folder}:/etc/cheesecake:ro", "nginx:alpine", *command, "-g", "daemon off;",
        )  # fmt: skip
        time.sleep(SETTLE_SECONDS)
        if started.returncode == 0 and container_state(NAME)[0] == "running":
            return None
        output = started if started.returncode else docker("logs", "--tail", "5", NAME)
        problem = f"The public address proxy did not start:\n{output.stdout}"
        log.error(problem)
        return problem
