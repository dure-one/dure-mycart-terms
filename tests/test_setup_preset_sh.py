"""
TDD tests for setup_preset.sh — RED phase written before implementation.
Uses a mock HTTP server (stdlib only, no extra deps) and subprocess.
"""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "setup_preset.sh")
PRESET_DIR = os.path.join(os.path.dirname(__file__), "..")
JQ = os.environ.get("JQ_PATH", "/usr/bin/jq")  # override if jq not in /usr/bin


# ---------------------------------------------------------------------------
# Minimal mock HTTP server
# ---------------------------------------------------------------------------
class _Handler(BaseHTTPRequestHandler):
    log_message = lambda *_: None  # silence request logs

    def _reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length)) if length else {}

    def do_GET(self):
        self.server.requests.append(("GET", self.path, {}))
        if self.path == "/api/_/pages":
            self._reply(200, {"success": True, "result": self.server.pages})
        elif self.path == "/api/ping":
            self._reply(200, {"pong": True})
        else:
            self._reply(404, {"success": False})

    def do_POST(self):
        body = self._read_body()
        self.server.requests.append(("POST", self.path, body))
        if self.path == "/api/sign/in":
            self._reply(200, {"success": True, "result": {"access_token": "tok"}})
        elif self.path == "/api/_/pages":
            self._reply(200, {"success": True})
        else:
            self._reply(404, {"success": False})

    def do_PATCH(self):
        body = self._read_body()
        self.server.requests.append(("PATCH", self.path, body))
        self._reply(200, {"success": True})


def _start_server(pages=None):
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    srv.pages = pages or []
    srv.requests = []
    t = threading.Thread(target=srv.serve_forever)
    t.daemon = True
    t.start()
    return srv


def _run(preset_type, base, env_extra=None):
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "MYCART_BASE": base,
        "MYCART_EMAIL": "admin@test.local",
        "MYCART_PASSWORD": "pw",
        "MYCART_PRESET_TYPE": preset_type,
        "JQ_PATH": JQ,
        # template vars
        "MYCART_SELLER_BUSINESS_NAME": "TestCo",
        "MYCART_SELLER_REPRESENTATIVE": "Alice",
        "MYCART_SELLER_CUSTOMER_SERVICE": "1234",
        "MYCART_SELLER_EMAIL": "info@test.local",
        "MYCART_SELLER_BUSINESS_REG_NUMBER": "REG001",
        "MYCART_SELLER_BUSINESS_ADDRESS": "123 Main St",
        "MYCART_SELLER_ECOMMERCE_LICENSE": "LIC001",
        "MYCART_DOMAIN": "test.local",
    }
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        ["/bin/sh", SCRIPT],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )


def _port(srv):
    return f"http://127.0.0.1:{srv.server_address[1]}"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_no_preset_type_exits_zero():
    """MYCART_PRESET_TYPE="" → exits 0, no HTTP traffic."""
    srv = _start_server()
    result = _run("", _port(srv))
    assert result.returncode == 0
    # no login call
    assert not any(r[1] == "/api/sign/in" for r in srv.requests)
    srv.shutdown()


def test_unknown_preset_exits_nonzero():
    """Unknown preset type → exits 1."""
    srv = _start_server()
    result = _run("bogus", _port(srv))
    assert result.returncode != 0
    srv.shutdown()


def test_no_credentials_exits_nonzero():
    """Preset type set but no EMAIL → exits 1."""
    srv = _start_server()
    result = _run("courier", _port(srv), {"MYCART_EMAIL": "", "MYCART_PASSWORD": ""})
    assert result.returncode != 0
    srv.shutdown()


def test_creates_new_page_when_missing():
    """Page slug not in existing pages → POST /api/_/pages."""
    srv = _start_server(pages=[])  # no existing pages
    result = _run("courier", _port(srv))
    assert result.returncode == 0
    posts = [r for r in srv.requests if r[0] == "POST" and r[1] == "/api/_/pages"]
    # courier preset has terms.md, privacy.md, cookie.md
    assert len(posts) >= 1
    slugs = [p[2].get("slug") for p in posts]
    assert "terms" in slugs
    srv.shutdown()


def test_patches_existing_page_content():
    """Page slug already exists → PATCH /api/_/pages/{id}/content, no POST."""
    existing = [{"id": "page-abc", "slug": "terms", "name": "Terms"}]
    srv = _start_server(pages=existing)
    result = _run("courier", _port(srv))
    assert result.returncode == 0
    patches = [r for r in srv.requests
               if r[0] == "PATCH" and "/pages/page-abc/content" in r[1]]
    posts_pages = [r for r in srv.requests
                   if r[0] == "POST" and r[1] == "/api/_/pages"
                   and r[2].get("slug") == "terms"]
    assert len(patches) >= 1
    assert len(posts_pages) == 0
    srv.shutdown()


def test_applies_settings_from_json():
    """Settings from default-settings.json → PATCH /api/_/settings/{key}."""
    srv = _start_server()
    result = _run("courier", _port(srv))
    assert result.returncode == 0
    setting_patches = [r for r in srv.requests
                       if r[0] == "PATCH" and r[1].startswith("/api/_/settings/")]
    # at least one setting should be patched
    assert len(setting_patches) >= 1
    srv.shutdown()


def test_template_vars_expanded_in_page_content():
    """Template {{MYCART_SELLER_BUSINESS_NAME}} is replaced with env value."""
    srv = _start_server(pages=[])
    result = _run("courier", _port(srv))
    assert result.returncode == 0
    posts = [r for r in srv.requests if r[0] == "POST" and r[1] == "/api/_/pages"]
    # find the terms page POST
    terms_post = next((p[2] for p in posts if p[2].get("slug") == "terms"), None)
    if terms_post and terms_post.get("content"):
        # should not contain un-expanded {{}} placeholders
        assert "{{MYCART_SELLER_BUSINESS_NAME}}" not in terms_post["content"]
    srv.shutdown()
