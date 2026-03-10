import streamlit as st
import json
import csv
import time
import datetime
import io
import math
import requests

# ── JWT / Auth ────────────────────────────────────────────────────────────────

def _b64url(data: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _make_jwt(service_account: dict) -> str:
    import json, hmac, hashlib
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    now = int(time.time())
    payload = _b64url(json.dumps({
        "iss": service_account["client_email"],
        "scope": "https://www.googleapis.com/auth/indexing",
        "aud": "https://oauth2.googleapis.com/token",
        "iat": now,
        "exp": now + 3600,
    }).encode())
    signing_input = f"{header}.{payload}".encode()

    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.hazmat.backends import default_backend

        private_key = serialization.load_pem_private_key(
            service_account["private_key"].encode(),
            password=None,
            backend=default_backend(),
        )
        signature = _b64url(private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256()))
    except ImportError:
        st.error("Missing `cryptography` package. Run: pip install cryptography")
        st.stop()

    return f"{header}.{payload}.{signature}"


def get_access_token(service_account: dict) -> str:
    jwt = _make_jwt(service_account)
    resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": jwt,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


# ── Indexing API ──────────────────────────────────────────────────────────────

def submit_url(url: str, token: str) -> dict:
    resp = requests.post(
        "https://indexing.googleapis.com/v3/urlNotifications:publish",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"url": url, "type": "URL_UPDATED"},
        timeout=15,
    )
    return {"status_code": resp.status_code, "response": resp.json()}


def check_url(url: str, token: str) -> dict:
    resp = requests.get(
        "https://indexing.googleapis.com/v3/urlNotifications/metadata",
        headers={"Authorization": f"Bearer {token}"},
        params={"url": url},
        timeout=15,
    )
    return {"status_code": resp.status_code, "response": resp.json()}


# ── Helpers ───────────────────────────────────────────────────────────────────

def parse_urls(raw: str) -> list[str]:
    lines = [l.strip() for l in raw.strip().splitlines() if l.strip()]
    urls = []
    for line in lines:
        # skip header row if CSV
        if line.lower() == "url":
            continue
        urls.append(line)
    return list(dict.fromkeys(urls))  # dedupe, preserve order


def results_to_csv(results: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["url", "action", "status_code", "result", "timestamp"])
    writer.writeheader()
    writer.writerows(results)
    return buf.getvalue()


# ── UI ────────────────────────────────────────────────────────────────────────

st.set_page_config(page_title="Bulk URL Indexer", page_icon="🔍", layout="wide")

st.title("Bulk URL Indexer")
st.caption("Google Indexing API -- submit or check URLs in bulk")

# ── Sidebar: service account ──────────────────────────────────────────────────
with st.sidebar:
    st.header("Service Account")
    st.markdown(
        "Upload your Google service account JSON key. "
        "Make sure the service account is added as an **Owner** in GSC."
    )
    sa_file = st.file_uploader("Service account JSON", type="json")
    service_account = None
    if sa_file:
        try:
            service_account = json.load(sa_file)
            st.success(f"Loaded: {service_account.get('client_email', 'unknown')}")
        except Exception as e:
            st.error(f"Invalid JSON: {e}")

    st.divider()
    st.markdown("**Quota**")
    st.markdown("Default: **200 requests/day**. The app throttles to 1 req/sec to avoid rate limits.")
    st.markdown("[Request higher quota](https://developers.google.com/search/apis/indexing-api/v3/quota-pricing)")

# ── Main: URL input ───────────────────────────────────────────────────────────
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("URLs")
    input_method = st.radio("Input method", ["Paste URLs", "Upload CSV"], horizontal=True)

    raw_urls = ""
    if input_method == "Paste URLs":
        raw_urls = st.text_area(
            "One URL per line",
            height=250,
            placeholder="https://example.com/page-1\nhttps://example.com/page-2",
        )
    else:
        csv_file = st.file_uploader("CSV file (column header: url)", type="csv")
        if csv_file:
            raw_urls = csv_file.read().decode("utf-8")

with col2:
    st.subheader("Action")
    action = st.radio(
        "What to do",
        ["Submit for indexing", "Check indexing status"],
        help="Submit sends URL_UPDATED. Check reads the last notification metadata.",
    )
    st.divider()
    delay = st.slider("Delay between requests (sec)", 0.5, 3.0, 1.0, 0.5)

# ── Parse & preview ───────────────────────────────────────────────────────────
urls = parse_urls(raw_urls) if raw_urls else []

if urls:
    st.info(f"{len(urls)} URL(s) detected -- {math.ceil(len(urls) / 200)} day(s) of quota needed at default limits.")

    with st.expander("Preview URLs"):
        for u in urls[:20]:
            st.text(u)
        if len(urls) > 20:
            st.caption(f"... and {len(urls) - 20} more")

# ── Run ───────────────────────────────────────────────────────────────────────
run = st.button("Run", type="primary", disabled=(not urls or not service_account))

if not service_account:
    st.warning("Upload your service account JSON in the sidebar to continue.")

if run and urls and service_account:
    results = []
    errors = 0

    try:
        token = get_access_token(service_account)
    except Exception as e:
        st.error(f"Auth failed: {e}")
        st.stop()

    progress = st.progress(0, text="Starting...")
    status_table = st.empty()

    for i, url in enumerate(urls):
        try:
            if action == "Submit for indexing":
                res = submit_url(url, token)
            else:
                res = check_url(url, token)

            code = res["status_code"]
            body = res["response"]

            if code == 200:
                result_str = "OK"
            elif code == 429:
                result_str = "QUOTA_EXCEEDED"
                errors += 1
            elif code == 403:
                result_str = "FORBIDDEN -- check GSC ownership"
                errors += 1
            else:
                result_str = body.get("error", {}).get("message", str(body))
                errors += 1

        except Exception as e:
            code = 0
            result_str = str(e)
            errors += 1

        results.append({
            "url": url,
            "action": action,
            "status_code": code,
            "result": result_str,
            "timestamp": datetime.datetime.utcnow().isoformat(),
        })

        progress.progress((i + 1) / len(urls), text=f"{i + 1}/{len(urls)} -- {url[:60]}...")

        # refresh table every 5 rows
        if (i + 1) % 5 == 0 or (i + 1) == len(urls):
            import pandas as pd
            status_table.dataframe(
                pd.DataFrame(results),
                use_container_width=True,
                hide_index=True,
            )

        if i < len(urls) - 1:
            time.sleep(delay)

    progress.empty()
    st.success(f"Done. {len(results) - errors}/{len(results)} successful.")

    # download
    st.download_button(
        label="Download results CSV",
        data=results_to_csv(results),
        file_name=f"indexing_results_{datetime.datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv",
        mime="text/csv",
    )
