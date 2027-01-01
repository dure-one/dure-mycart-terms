"""
TDD tests for setup_preset.py — written before implementation (red phase).
"""
import importlib.util
import json
import os
import sys
import pytest
import responses as resp_lib

BASE = "http://test.local"
TOKEN = "test-token"
_TERMS_DIR = os.path.dirname(__file__)
_ROOT = os.path.join(_TERMS_DIR, "..")

_cached_mod = None


def _load():
    global _cached_mod
    if _cached_mod is not None:
        return _cached_mod
    path = os.path.join(_ROOT, "setup_preset.py")
    spec = importlib.util.spec_from_file_location("setup_preset", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    _cached_mod = m
    return m


def _preset(name):
    return os.path.join(_ROOT, name)


def _ok():
    return {"success": True}


def _mock_pages(*pages):
    resp_lib.add(resp_lib.GET, f"{BASE}/api/_/pages",
                 json={"success": True, "result": list(pages)})


# ---------------------------------------------------------------------------
# Test 1: existing page → PATCH content, no POST
# ---------------------------------------------------------------------------
@resp_lib.activate
def test_overwrites_existing_page_content(tmp_path):
    m = _load()
    (tmp_path / "terms.md").write_text("Terms content")
    _mock_pages({"id": "page-abc", "slug": "terms"})
    resp_lib.add(resp_lib.PATCH, f"{BASE}/api/_/pages/page-abc/content", json=_ok())

    created, updated = m.setup_pages(BASE, str(tmp_path), {}, TOKEN)

    patch_calls = [c for c in resp_lib.calls
                   if "page-abc/content" in c.request.url and c.request.method == "PATCH"]
    post_calls = [c for c in resp_lib.calls if c.request.method == "POST"]
    assert updated == 1
    assert created == 0
    assert len(patch_calls) == 1
    assert len(post_calls) == 0


# ---------------------------------------------------------------------------
# Test 2: missing page → POST, no PATCH
# ---------------------------------------------------------------------------
@resp_lib.activate
def test_creates_missing_page(tmp_path):
    m = _load()
    (tmp_path / "terms.md").write_text("Terms content")
    _mock_pages()
    resp_lib.add(resp_lib.POST, f"{BASE}/api/_/pages", json=_ok())

    created, updated = m.setup_pages(BASE, str(tmp_path), {}, TOKEN)

    post_calls = [c for c in resp_lib.calls if c.request.method == "POST"]
    assert created == 1
    assert updated == 0
    assert len(post_calls) == 1
    body = json.loads(post_calls[0].request.body)
    assert body["slug"] == "terms"
    assert body["active"] is True
    assert body["name"] == "Terms of Service"


# ---------------------------------------------------------------------------
# Test 3: courier preset → 3 pages (terms, privacy, cookie; no returns.md)
# ---------------------------------------------------------------------------
@resp_lib.activate
def test_creates_all_pages_courier():
    m = _load()
    _mock_pages()
    resp_lib.add(resp_lib.POST, f"{BASE}/api/_/pages", json=_ok())

    created, updated = m.setup_pages(BASE, _preset("courier"), {}, TOKEN)

    post_calls = [c for c in resp_lib.calls if c.request.method == "POST"]
    assert created == 3
    assert updated == 0
    assert len(post_calls) == 3
    slugs = [json.loads(c.request.body)["slug"] for c in post_calls]
    assert sorted(slugs) == ["cookie", "privacy", "terms"]


# ---------------------------------------------------------------------------
# Test 4: retails preset → 4 pages (terms, privacy, cookie, returns)
# ---------------------------------------------------------------------------
@resp_lib.activate
def test_creates_returns_page_when_present():
    m = _load()
    _mock_pages()
    resp_lib.add(resp_lib.POST, f"{BASE}/api/_/pages", json=_ok())

    created, updated = m.setup_pages(BASE, _preset("retails"), {}, TOKEN)

    post_calls = [c for c in resp_lib.calls if c.request.method == "POST"]
    assert created == 4
    assert updated == 0
    assert len(post_calls) == 4
    slugs = [json.loads(c.request.body)["slug"] for c in post_calls]
    assert "returns" in slugs


# ---------------------------------------------------------------------------
# Test 5: apply_settings patches non-skipped keys
# ---------------------------------------------------------------------------
@resp_lib.activate
def test_applies_settings():
    m = _load()
    settings_data = {
        "settings": {
            "currency": "KRW",
            "site_name": "Shop",
            "installed": "true",    # SKIP_PATCH — must not be sent
            "branding_logo": "x",   # GROUP_ONLY — must not be sent
        },
        "special": {
            "waf_config": {"config": ""},
            "waf_pathrules": {"allow": []},  # None patch — must not be sent
            "sellerinfo": {"business_name": "Test"},
        },
    }
    resp_lib.add(resp_lib.PATCH, f"{BASE}/api/_/settings/currency", json=_ok())
    resp_lib.add(resp_lib.PATCH, f"{BASE}/api/_/settings/site_name", json=_ok())
    resp_lib.add(resp_lib.PATCH, f"{BASE}/api/_/settings/waf", json=_ok())
    resp_lib.add(resp_lib.PATCH, f"{BASE}/api/_/settings/sellerinfo", json=_ok())

    count = m.apply_settings(BASE, settings_data, {}, TOKEN)

    assert count == 4
    patch_urls = [c.request.url for c in resp_lib.calls if c.request.method == "PATCH"]
    assert not any("installed" in u for u in patch_urls)
    assert not any("branding_logo" in u for u in patch_urls)
    assert not any("waf_pathrules" in u for u in patch_urls)


# ---------------------------------------------------------------------------
# Test 6: template vars substituted in page content
# ---------------------------------------------------------------------------
@resp_lib.activate
def test_fills_template_vars(tmp_path):
    m = _load()
    (tmp_path / "privacy.md").write_text("Hello {{MYCART_SELLER_BUSINESS_NAME}}")
    _mock_pages()
    resp_lib.add(resp_lib.POST, f"{BASE}/api/_/pages", json=_ok())

    template_vars = {"MYCART_SELLER_BUSINESS_NAME": "Acme Corp"}
    created, _ = m.setup_pages(BASE, str(tmp_path), template_vars, TOKEN)

    post_calls = [c for c in resp_lib.calls if c.request.method == "POST"]
    assert created == 1
    body = json.loads(post_calls[0].request.body)
    assert "Acme Corp" in body["content"]
    assert "{{MYCART_SELLER_BUSINESS_NAME}}" not in body["content"]


# ---------------------------------------------------------------------------
# Test 7: unknown preset → exit 1
# ---------------------------------------------------------------------------
def test_unknown_preset_exits_nonzero(tmp_path):
    m = _load()
    with pytest.raises(SystemExit) as exc:
        m.run(BASE, "bogus_preset", str(tmp_path), "admin@test.com", "pass", {})
    assert exc.value.code == 1


# ---------------------------------------------------------------------------
# Test 8: empty PRESET_TYPE → exit 0, no API calls
# ---------------------------------------------------------------------------
@resp_lib.activate
def test_no_preset_is_noop():
    m = _load()
    original = m.PRESET_TYPE
    m.PRESET_TYPE = ""
    try:
        with pytest.raises(SystemExit) as exc:
            m.main()
        assert exc.value.code == 0
        assert len(resp_lib.calls) == 0
    finally:
        m.PRESET_TYPE = original
