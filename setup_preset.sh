#!/bin/sh
# Preset setup: create/overwrite legal pages and apply default settings.
# Deps: curl, jq, envsubst (all available in dure-mycart container).
#
# Usage (env vars):
#   MYCART_BASE=http://127.0.0.1:80
#   MYCART_EMAIL=admin@example.com
#   MYCART_PASSWORD=...
#   MYCART_PRESET_TYPE=courier
#   MYCART_SELLER_BUSINESS_NAME=...  (template vars)

BASE="${MYCART_BASE:-http://127.0.0.1:80}"
EMAIL="${MYCART_EMAIL:-}"
PASSWORD="${MYCART_PASSWORD:-}"
PRESET_TYPE="${MYCART_PRESET_TYPE:-}"

# Allow override for testing; container ships jq at /usr/local/bin/jq
JQ="${JQ_PATH:-/usr/local/bin/jq}"
ENVSUBST="${ENVSUBST_PATH:-/usr/bin/envsubst}"

SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"

KNOWN_PRESETS="courier develop food freight lodging moving publishing retails taxi"
SKIP_PATCH="installed jwt_secret account_jwt_secret password"
GROUP_ONLY="branding_logo branding_favicon branding_tagline waf_iplists"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
_in_list() { echo " $1 " | grep -qF " $2 "; }

_curl() {
    /usr/bin/curl -sf \
        -H "Content-Type: application/json" \
        "$@"
}

_auth_curl() {
    _curl -H "Authorization: Bearer $TOKEN" "$@"
}

# Convert {{VAR}} placeholders to ${VAR} then expand via envsubst.
# Safe for values containing any character; sed only transforms marker format.
_expand_template() {
    sed \
        's/{{MYCART_SELLER_BUSINESS_NAME}}/${MYCART_SELLER_BUSINESS_NAME}/g
         s/{{MYCART_SELLER_REPRESENTATIVE}}/${MYCART_SELLER_REPRESENTATIVE}/g
         s/{{MYCART_SELLER_CUSTOMER_SERVICE}}/${MYCART_SELLER_CUSTOMER_SERVICE}/g
         s/{{MYCART_SELLER_EMAIL}}/${MYCART_SELLER_EMAIL}/g
         s/{{MYCART_SELLER_BUSINESS_REG_NUMBER}}/${MYCART_SELLER_BUSINESS_REG_NUMBER}/g
         s/{{MYCART_SELLER_BUSINESS_ADDRESS}}/${MYCART_SELLER_BUSINESS_ADDRESS}/g
         s/{{MYCART_SELLER_ECOMMERCE_LICENSE}}/${MYCART_SELLER_ECOMMERCE_LICENSE}/g
         s/{{MYCART_DOMAIN}}/${MYCART_DOMAIN}/g' \
    | "$ENVSUBST"
}

# ---------------------------------------------------------------------------
# Noop if no preset type
# ---------------------------------------------------------------------------
if [ -z "$PRESET_TYPE" ]; then
    echo "[preset] MYCART_PRESET_TYPE not set, skipping"
    exit 0
fi

# ---------------------------------------------------------------------------
# Validate
# ---------------------------------------------------------------------------
if ! _in_list "$KNOWN_PRESETS" "$PRESET_TYPE"; then
    echo "[preset] unknown preset '$PRESET_TYPE'. known: $KNOWN_PRESETS" >&2
    exit 1
fi

if [ -z "$EMAIL" ] || [ -z "$PASSWORD" ]; then
    echo "[preset] MYCART_EMAIL and MYCART_PASSWORD required" >&2
    exit 1
fi

if ! command -v "$JQ" >/dev/null 2>&1; then
    echo "[preset] jq not found at $JQ" >&2
    exit 1
fi

PRESET_DIR="$SCRIPT_DIR/$PRESET_TYPE"
SETTINGS_FILE="$PRESET_DIR/default-settings.json"

if [ ! -f "$SETTINGS_FILE" ]; then
    echo "[preset] missing $SETTINGS_FILE" >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
LOGIN_RESP=$(_curl -X POST "$BASE/api/sign/in" \
    -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")

if ! echo "$LOGIN_RESP" | "$JQ" -e '.success == true' >/dev/null 2>&1; then
    echo "[preset] login failed: $(echo "$LOGIN_RESP" | "$JQ" -r '.message // "unknown"')" >&2
    exit 1
fi

TOKEN=$(echo "$LOGIN_RESP" | "$JQ" -r '.result.access_token')

# ---------------------------------------------------------------------------
# Pages: build slug→id map (stored as lines "slug id")
# ---------------------------------------------------------------------------
PAGES_RESP=$(_auth_curl "$BASE/api/_/pages")
PAGE_MAP=$(echo "$PAGES_RESP" | "$JQ" -r '.result[]? | "\(.slug) \(.id)"' 2>/dev/null || true)

_page_id() {
    echo "$PAGE_MAP" | awk -v s="$1" '$1==s{print $2; exit}'
}

# ---------------------------------------------------------------------------
# Setup pages
# ---------------------------------------------------------------------------
PAGE_CREATED=0
PAGE_UPDATED=0

for md_file in terms.md privacy.md cookie.md returns.md; do
    path="$PRESET_DIR/$md_file"
    [ -f "$path" ] || continue

    slug="${md_file%.md}"
    case "$slug" in
        terms)   name="Terms of Service" ;;
        privacy) name="Privacy Policy" ;;
        cookie)  name="Cookie Policy" ;;
        returns) name="Return Policy" ;;
        *)       name="$slug" ;;
    esac

    content=$(_expand_template < "$path")
    content_json=$(printf '%s' "$content" | "$JQ" -Rs '.')

    existing_id=$(_page_id "$slug")
    if [ -n "$existing_id" ]; then
        resp=$(_auth_curl -X PATCH "$BASE/api/_/pages/$existing_id/content" \
            -d "{\"content\":$content_json}")
        if echo "$resp" | "$JQ" -e '.success == true' >/dev/null 2>&1; then
            PAGE_UPDATED=$((PAGE_UPDATED + 1))
        else
            echo "[preset] warn update $slug: $(echo "$resp" | "$JQ" -r '.message // "?"')" >&2
        fi
    else
        resp=$(_auth_curl -X POST "$BASE/api/_/pages" \
            -d "{\"name\":\"$name\",\"slug\":\"$slug\",\"content\":$content_json,\"active\":true}")
        if echo "$resp" | "$JQ" -e '.success == true' >/dev/null 2>&1; then
            PAGE_CREATED=$((PAGE_CREATED + 1))
        else
            echo "[preset] warn create $slug: $(echo "$resp" | "$JQ" -r '.message // "?"')" >&2
        fi
    fi
done

# ---------------------------------------------------------------------------
# Apply settings
# ---------------------------------------------------------------------------
SETTINGS_COUNT=0
_TMPKEYS=$(mktemp /tmp/preset_keys.XXXXXX)

"$JQ" -r '.settings | keys[]' "$SETTINGS_FILE" > "$_TMPKEYS" 2>/dev/null || true

while IFS= read -r key; do
    _in_list "$SKIP_PATCH" "$key" && continue
    _in_list "$GROUP_ONLY" "$key" && continue

    type=$("$JQ" -r --arg k "$key" '.settings[$k] | type' "$SETTINGS_FILE")
    [ "$type" = "null" ] && continue

    if [ "$type" = "string" ]; then
        raw=$("$JQ" -r --arg k "$key" '.settings[$k]' "$SETTINGS_FILE")
        expanded=$(printf '%s' "$raw" | _expand_template)
        body=$(printf '{"value":%s}' "$(printf '%s' "$expanded" | "$JQ" -Rs '.')")
    else
        body=$("$JQ" -c --arg k "$key" '.settings[$k]' "$SETTINGS_FILE")
    fi

    resp=$(_auth_curl -X PATCH "$BASE/api/_/settings/$key" -d "$body")
    if echo "$resp" | "$JQ" -e '.success == true' >/dev/null 2>&1; then
        SETTINGS_COUNT=$((SETTINGS_COUNT + 1))
    else
        echo "[preset] warn settings $key: $(echo "$resp" | "$JQ" -r '.message // "?"')" >&2
    fi
done < "$_TMPKEYS"

rm -f "$_TMPKEYS"

# Special: sellerinfo
if "$JQ" -e '.special.sellerinfo' "$SETTINGS_FILE" >/dev/null 2>&1; then
    body=$("$JQ" -c '.special.sellerinfo' "$SETTINGS_FILE")
    resp=$(_auth_curl -X PATCH "$BASE/api/_/settings/sellerinfo" -d "$body")
    if echo "$resp" | "$JQ" -e '.success == true' >/dev/null 2>&1; then
        SETTINGS_COUNT=$((SETTINGS_COUNT + 1))
    else
        echo "[preset] warn sellerinfo: $(echo "$resp" | "$JQ" -r '.message // "?"')" >&2
    fi
fi

# Special: waf_config
if "$JQ" -e '.special.waf_config' "$SETTINGS_FILE" >/dev/null 2>&1; then
    body=$("$JQ" -c '.special.waf_config' "$SETTINGS_FILE")
    resp=$(_auth_curl -X PATCH "$BASE/api/_/settings/waf" -d "$body")
    if echo "$resp" | "$JQ" -e '.success == true' >/dev/null 2>&1; then
        SETTINGS_COUNT=$((SETTINGS_COUNT + 1))
    else
        echo "[preset] warn waf_config: $(echo "$resp" | "$JQ" -r '.message // "?"')" >&2
    fi
fi

# Special: responder
if "$JQ" -e '.special.responder' "$SETTINGS_FILE" >/dev/null 2>&1; then
    body=$("$JQ" -c '.special.responder' "$SETTINGS_FILE")
    resp=$(_auth_curl -X PATCH "$BASE/api/_/settings/responder" -d "$body")
    if echo "$resp" | "$JQ" -e '.success == true' >/dev/null 2>&1; then
        SETTINGS_COUNT=$((SETTINGS_COUNT + 1))
    else
        echo "[preset] warn responder: $(echo "$resp" | "$JQ" -r '.message // "?"')" >&2
    fi
fi

echo "[preset] done: $SETTINGS_COUNT settings, $((PAGE_CREATED + PAGE_UPDATED)) pages ($PAGE_UPDATED updated, $PAGE_CREATED created)"
