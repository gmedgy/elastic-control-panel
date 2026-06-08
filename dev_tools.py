from __future__ import annotations

import json
import shlex
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit

import pandas as pd
import streamlit as st

from es_client import ESConfig, es_raw_request, filter_dataframe, json_to_dataframe, parse_extra_params, render_http_error


def _clean_params(params: Optional[Dict[str, Any]]) -> Dict[str, str]:
    cleaned: Dict[str, str] = {}
    for key, value in (params or {}).items():
        if value is None or value == "":
            continue
        cleaned[str(key)] = str(value)
    return cleaned


def _target_from_parts(path: str, params: Optional[Dict[str, Any]] = None) -> str:
    path = (path or "/").strip()
    if not path.startswith("/"):
        path = f"/{path}"
    query = urlencode(_clean_params(params))
    return path + (f"?{query}" if query else "")


def build_console_text(method: str, path: str, params: Optional[Dict[str, Any]] = None, body: str = "") -> str:
    """Build a Kibana-Console-style request block: METHOD /path?params then optional body."""
    first_line = f"{(method or 'GET').upper()} {_target_from_parts(path, params)}"
    body = (body or "").strip()
    if body:
        return f"{first_line}\n{body}"
    return first_line


def _split_first_request_line(console_text: str) -> Tuple[str, str, str]:
    """Return method, target, body from a minimal Kibana-Console-like request."""
    lines = (console_text or "").splitlines()
    first_index = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("//"):
            continue
        first_index = idx
        break

    if first_index is None:
        return "GET", "/", ""

    first = lines[first_index].strip()
    body = "\n".join(lines[first_index + 1 :]).strip()

    try:
        parts = shlex.split(first)
    except ValueError:
        parts = first.split(maxsplit=1)

    methods = {"GET", "POST", "PUT", "DELETE", "HEAD", "PATCH"}
    if not parts:
        return "GET", "/", body

    if parts[0].upper() in methods:
        method = parts[0].upper()
        target = parts[1] if len(parts) > 1 else "/"
    else:
        method = "GET"
        target = parts[0]

    return method, target, body


def parse_console_text(console_text: str) -> Tuple[str, str, Dict[str, str], str]:
    """Parse METHOD /path?query followed by an optional body."""
    method, target, body = _split_first_request_line(console_text)
    target = (target or "/").strip()

    # Accept accidental full URLs but only send the path/query part to the configured ES host.
    if target.startswith("http://") or target.startswith("https://"):
        parsed = urlsplit(target)
        path = parsed.path or "/"
        params = {k: v for k, v in parse_qsl(parsed.query, keep_blank_values=True)}
    else:
        if not target.startswith("/"):
            target = f"/{target}"
        parsed = urlsplit(target)
        path = parsed.path or "/"
        params = {k: v for k, v in parse_qsl(parsed.query, keep_blank_values=True)}

    return method, path, params, body


def _console_request(method: str, path: str, params: Dict[str, str], body: str) -> str:
    return build_console_text(method, path, params, body)


def _curl_request(config: ESConfig, method: str, path: str, params: Dict[str, str], body: str) -> str:
    target = _target_from_parts(path, params)
    url = f"{config.base_url}{target}"
    auth_part = " -u \"$ES_USERNAME:$ES_PASSWORD\"" if config.username else ""
    insecure_part = " -k" if not config.verify_tls else ""
    if body.strip():
        safe_body = body.strip().replace("'", "'\"'\"'")
        return f"curl -s{auth_part}{insecure_part} -X {method.upper()} \"{url}\" -H 'Content-Type: application/json' -d '{safe_body}' | jq ."
    return f"curl -s{auth_part}{insecure_part} -X {method.upper()} \"{url}\" | jq ."


def _python_request(config: ESConfig, method: str, path: str, params: Dict[str, str], body: str) -> str:
    path = path if path.startswith("/") else f"/{path}"
    params_repr = json.dumps(_clean_params(params), indent=4)
    body_text = body.strip()
    body_block = "json=body," if body_text else ""
    body_assign = f"\nbody = {body_text}\n" if body_text else ""
    auth_line = "auth=(os.getenv('ES_USERNAME'), os.getenv('ES_PASSWORD'))," if config.username else "# auth=(os.getenv('ES_USERNAME'), os.getenv('ES_PASSWORD')),"
    verify_value = "True" if config.verify_tls else "False"
    return f"""import os
import requests

base_url = {config.base_url!r}
path = {path!r}
params = {params_repr}{body_assign}
response = requests.request(
    {method.upper()!r},
    base_url + path,
    params=params,
    {body_block}
    {auth_line}
    verify={verify_value},
    timeout={config.timeout},
)
response.raise_for_status()
print(response.json())
"""


def render_response(result: Dict[str, Any], key_prefix: str) -> None:
    status = result.get("status_code", "-")
    elapsed = result.get("elapsed_ms", "-")
    url = result.get("url", "")
    ok = bool(result.get("ok"))
    if ok:
        st.success(f"HTTP {status} in {elapsed} ms")
    else:
        st.error(f"HTTP {status} in {elapsed} ms")
    if url:
        st.caption(url)

    json_data = result.get("json")
    table = json_to_dataframe(json_data) if json_data is not None else pd.DataFrame()

    tab_json, tab_table, tab_raw, tab_headers = st.tabs(["JSON response", "Tabular view", "Raw text", "Headers"])
    with tab_json:
        if json_data is not None:
            st.json(json_data)
        else:
            st.info("Response is not valid JSON.")
    with tab_table:
        if table.empty:
            st.info("No table could be derived from the response.")
        else:
            search = st.text_input("Search response table", key=f"{key_prefix}_response_search")
            filtered = filter_dataframe(table, search)
            st.dataframe(filtered, use_container_width=True, hide_index=True)
            st.download_button(
                "Download response CSV",
                filtered.to_csv(index=False).encode("utf-8"),
                f"{key_prefix}_response.csv",
                "text/csv",
                key=f"{key_prefix}_download_response_csv",
            )
    with tab_raw:
        st.code(result.get("text", ""), language="json" if json_data is not None else "text")
    with tab_headers:
        headers = result.get("headers", {}) or {}
        st.dataframe(pd.DataFrame([{"header": k, "value": v} for k, v in headers.items()]), use_container_width=True, hide_index=True)


def render_editable_dev_tools(
    config: ESConfig,
    key_prefix: str,
    default_method: str = "GET",
    default_path: str = "/",
    default_params: Optional[Dict[str, Any]] = None,
    default_body: str = "",
    title: str = "Dev Tools",
) -> None:
    """Interactive Kibana-Console-style request runner for any Elasticsearch API page."""
    st.divider()
    st.subheader(title)
    st.caption("Edit one request block like Kibana Dev Tools: `METHOD /path?param=value`, followed by an optional JSON body.")

    editor_key = f"{key_prefix}_dev_console_editor"
    result_key = f"{key_prefix}_dev_result"
    default_console = build_console_text(default_method, default_path, default_params or {}, default_body)

    if editor_key not in st.session_state:
        st.session_state[editor_key] = default_console

    col_reset, col_hint = st.columns([1, 4])
    if col_reset.button("Load current request", key=f"{key_prefix}_dev_load_default"):
        st.session_state[editor_key] = default_console
    col_hint.caption("Header line contains method, path, and query parameters. Body starts on the next line.")

    console_text = st.text_area(
        "Console request",
        height=260,
        key=editor_key,
        help="Examples: GET /_cat/indices?format=json or POST /logstash-*/_search followed by a JSON body.",
    )

    try:
        method, path, parsed_params, body = parse_console_text(console_text)
        parsed_ok = True
    except Exception as error:
        method, path, parsed_params, body = "GET", "/", {}, ""
        parsed_ok = False
        st.error("Could not parse the request header line.")
        st.code(str(error))

    if parsed_ok:
        st.caption(f"Parsed request: `{method} {_target_from_parts(path, parsed_params)}`")

    col_run, col_preview = st.columns([1, 5])
    run = col_run.button("Send request", type="primary", key=f"{key_prefix}_dev_send", disabled=not parsed_ok)
    with col_preview.expander("Generated request snippets", expanded=False):
        st.markdown("**Kibana Dev Tools**")
        st.code(_console_request(method, path, parsed_params, body), language="http")
        st.markdown("**curl**")
        st.code(_curl_request(config, method, path, parsed_params, body), language="bash")
        st.markdown("**Python requests**")
        st.code(_python_request(config, method, path, parsed_params, body), language="python")

    if run:
        try:
            st.session_state[result_key] = es_raw_request(config, method, path, parsed_params, body)
        except Exception as error:
            render_http_error(error)

    if result_key in st.session_state:
        render_response(st.session_state[result_key], key_prefix)
    else:
        st.info("No Dev Tools response yet. Click **Send request** to run the editable request.")
