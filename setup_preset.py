#!/usr/bin/env python3
"""
Preset setup: create or overwrite legal pages and apply default settings.

Usage:
  MYCART_BASE=http://localhost:80 \\
  MYCART_EMAIL=admin@example.com \\
  MYCART_PASSWORD=... \\
  MYCART_PRESET_TYPE=courier \\
  python3 setup_preset.py

Known presets: courier develop food freight lodging moving publishing retails taxi
"""
import json
import os
import sys
import requests

BASE = os.getenv("MYCART_BASE", "http://localhost:80")
EMAIL = os.getenv("MYCART_EMAIL", "")
PASSWORD = os.getenv("MYCART_PASSWORD", "")
PRESET_TYPE = os.getenv("MYCART_PRESET_TYPE", "")

KNOWN_PRESETS = [
    "courier", "develop", "food", "freight", "lodging",
    "moving", "publishing", "retails", "taxi",
]

TEMPLATE_VARS = {
    "MYCART_SELLER_BUSINESS_NAME": os.getenv("MYCART_SELLER_BUSINESS_NAME", ""),
    "MYCART_SELLER_REPRESENTATIVE": os.getenv("MYCART_SELLER_REPRESENTATIVE", ""),
    "MYCART_SELLER_CUSTOMER_SERVICE": os.getenv("MYCART_SELLER_CUSTOMER_SERVICE", ""),
    "MYCART_SELLER_EMAIL": os.getenv("MYCART_SELLER_EMAIL", ""),
    "MYCART_SELLER_BUSINESS_REG_NUMBER": os.getenv("MYCART_SELLER_BUSINESS_REG_NUMBER", ""),
    "MYCART_SELLER_BUSINESS_ADDRESS": os.getenv("MYCART_SELLER_BUSINESS_ADDRESS", ""),
    "MYCART_SELLER_ECOMMERCE_LICENSE": os.getenv("MYCART_SELLER_ECOMMERCE_LICENSE", ""),
    "MYCART_DOMAIN": os.getenv("MYCART_DOMAIN", ""),
}

PAGE_NAMES = {
    "terms": "Terms of Service",
    "privacy": "Privacy Policy",
    "cookie": "Cookie Policy",
    "returns": "Return Policy",
}

# Mirrored from scripts/settings.py
SKIP_PATCH = {"installed", "jwt_secret", "account_jwt_secret", "password"}
GROUP_ONLY = {"branding_logo", "branding_favicon", "branding_tagline", "waf_iplists"}
# (get_path, patch_method, patch_path) — None patch_method means skip
SPECIAL = {
    "waf_config":    (None, "PATCH", "/api/_/settings/waf"),
    "waf_pathrules": (None, None,    None),
    "sellerinfo":    (None, "PATCH", "/api/_/settings/sellerinfo"),
    "responder":     (None, "PATCH", "/api/_/settings/responder"),
}


def login(base, email, password):
    try:
        resp = requests.post(f"{base}/api/sign/in",
                             json={"email": email, "password": password})
        data = resp.json()
    except Exception as exc:
        print(f"[preset] login error: {exc}", file=sys.stderr)
        sys.exit(1)
    if not data.get("success"):
        print(f"[preset] login failed: {data.get('message')}", file=sys.stderr)
        sys.exit(1)
    return data["result"]["access_token"]


def get_pages(base, token):
    resp = requests.get(f"{base}/api/_/pages",
                        headers={"Authorization": f"Bearer {token}"})
    return resp.json().get("result") or []


def fill_template(content, vars):
    for k, v in vars.items():
        content = content.replace(f"{{{{{k}}}}}", v)
    return content


def apply_settings(base, settings_data, template_vars, token):
    headers = {"Authorization": f"Bearer {token}"}
    count = 0

    for key, val in settings_data.get("settings", {}).items():
        if key in SKIP_PATCH or key in GROUP_ONLY:
            continue
        if isinstance(val, str):
            body = {"value": fill_template(val, template_vars)}
        else:
            body = json.loads(fill_template(json.dumps(val), template_vars))
        resp = requests.patch(f"{base}/api/_/settings/{key}", json=body, headers=headers)
        if resp.json().get("success"):
            count += 1
        else:
            print(f"[preset] warn settings {key}: {resp.json().get('message')}", file=sys.stderr)

    for name, val in settings_data.get("special", {}).items():
        _, patch_method, patch_path = SPECIAL.get(name, (None, None, None))
        if not patch_method or not patch_path:
            continue
        body = json.loads(fill_template(json.dumps(val), template_vars))
        resp = requests.patch(f"{base}{patch_path}", json=body, headers=headers)
        if resp.json().get("success"):
            count += 1
        else:
            print(f"[preset] warn special {name}: {resp.json().get('message')}", file=sys.stderr)

    return count


def setup_pages(base, preset_dir, template_vars, token):
    headers = {"Authorization": f"Bearer {token}"}
    existing = {p["slug"]: p["id"] for p in get_pages(base, token)
                if "slug" in p and "id" in p}

    created = 0
    updated = 0

    for md_file in ["terms.md", "privacy.md", "cookie.md", "returns.md"]:
        path = os.path.join(preset_dir, md_file)
        if not os.path.isfile(path):
            continue
        slug = md_file[:-3]  # strip .md
        name = PAGE_NAMES.get(slug, slug.title())
        with open(path, encoding="utf-8") as f:
            content = fill_template(f.read(), template_vars)

        if slug in existing:
            resp = requests.patch(
                f"{base}/api/_/pages/{existing[slug]}/content",
                json={"content": content},
                headers=headers,
            )
            if resp.json().get("success"):
                updated += 1
            else:
                print(f"[preset] warn update {slug}: {resp.json().get('message')}", file=sys.stderr)
        else:
            resp = requests.post(
                f"{base}/api/_/pages",
                json={"name": name, "slug": slug, "content": content, "active": True},
                headers=headers,
            )
            if resp.json().get("success"):
                created += 1
            else:
                print(f"[preset] warn create {slug}: {resp.json().get('message')}", file=sys.stderr)

    return created, updated


def run(base, preset_type, script_dir, email, password, template_vars):
    if preset_type not in KNOWN_PRESETS:
        print(f"[preset] unknown preset '{preset_type}'. known: {', '.join(KNOWN_PRESETS)}", file=sys.stderr)
        sys.exit(1)

    preset_dir = os.path.join(script_dir, preset_type)
    settings_file = os.path.join(preset_dir, "default-settings.json")

    token = login(base, email, password)

    with open(settings_file, encoding="utf-8") as f:
        settings_data = json.load(f)

    settings_count = apply_settings(base, settings_data, template_vars, token)
    created, updated = setup_pages(base, preset_dir, template_vars, token)

    print(f"[preset] done: {settings_count} settings, {created + updated} pages "
          f"({updated} updated, {created} created)")
    return settings_count, created, updated


def main():
    if not PRESET_TYPE:
        print("[preset] MYCART_PRESET_TYPE not set, skipping")
        sys.exit(0)
    if not EMAIL or not PASSWORD:
        print("[preset] MYCART_EMAIL and MYCART_PASSWORD required", file=sys.stderr)
        sys.exit(1)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    run(BASE, PRESET_TYPE, script_dir, EMAIL, PASSWORD, TEMPLATE_VARS)


if __name__ == "__main__":
    main()
