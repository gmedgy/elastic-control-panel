from __future__ import annotations

import json
import os
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.parse import quote, parse_qsl

import pandas as pd
import requests
import streamlit as st
from requests.auth import HTTPBasicAuth

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - fallback when python-dotenv is not installed yet
    load_dotenv = None


PROJECT_DIR = Path(__file__).resolve().parent
DOTENV_PATH = PROJECT_DIR / ".env"


def _load_env_file() -> None:
    """Load local .env defaults without overwriting real environment variables."""
    if load_dotenv is not None:
        load_dotenv(DOTENV_PATH, override=False)
        return

    if not DOTENV_PATH.exists():
        return

    for raw_line in DOTENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_env_file()


def env_first(names: list[str], default: str = "") -> str:
    for name in names:
        value = os.getenv(name)
        if value is not None and value != "":
            return value
    return default


def env_bool(names: list[str], default: bool = True) -> bool:
    value = env_first(names, "")
    if value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def env_int(names: list[str], default: int) -> int:
    value = env_first(names, "")
    if value == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


@dataclass(frozen=True)
class ESConfig:
    base_url: str
    username: str = ""
    password: str = ""
    verify_tls: bool = True
    timeout: int = 15


def clean_base_url(url: str) -> str:
    return url.strip().rstrip("/")


def quote_path_value(value: str) -> str:
    """Quote a path segment while preserving common Elasticsearch wildcard chars."""
    return quote(value.strip(), safe="*,._-:")


def sidebar_connection() -> ESConfig:
    st.sidebar.header("Connection")

    default_base_url = env_first(
        ["ELASTICSEARCH_HOST", "ELASTICSEARCH_URL", "ES_HOST", "ES_URL"],
        "http://localhost:9200",
    )
    default_username = env_first(
        ["ELASTICSEARCH_USERNAME", "ELASTICSEARCH_USER", "ES_USERNAME", "ES_USER"],
        "",
    )
    default_password = env_first(
        ["ELASTICSEARCH_PASSWORD", "ES_PASSWORD"],
        "",
    )
    default_verify_tls = env_bool(
        ["ELASTICSEARCH_VERIFY_TLS", "ES_VERIFY_TLS"],
        True,
    )
    default_timeout = env_int(
        ["ELASTICSEARCH_TIMEOUT", "ES_TIMEOUT"],
        15,
    )

    with st.sidebar.expander(".env defaults", expanded=False):
        if DOTENV_PATH.exists():
            st.success(f"Loaded defaults from {DOTENV_PATH.name}")
        else:
            st.info("Create a .env file to set default connection values.")
        st.code(
            "ELASTICSEARCH_HOST=http://localhost:9200\n"
            "ELASTICSEARCH_USERNAME=elastic\n"
            "ELASTICSEARCH_PASSWORD=changeme\n"
            "ELASTICSEARCH_VERIFY_TLS=true\n"
            "ELASTICSEARCH_TIMEOUT=15",
            language="dotenv",
        )

    base_url = st.sidebar.text_input("Elasticsearch URL", value=default_base_url)
    username = st.sidebar.text_input("Username", value=default_username)
    password = st.sidebar.text_input("Password", value=default_password, type="password")
    verify_tls = st.sidebar.checkbox("Verify TLS certificate", value=default_verify_tls)
    timeout = st.sidebar.number_input(
        "HTTP timeout seconds",
        min_value=3,
        max_value=120,
        value=max(3, min(120, int(default_timeout))),
    )

    return ESConfig(
        base_url=clean_base_url(base_url),
        username=username.strip(),
        password=password,
        verify_tls=verify_tls,
        timeout=int(timeout),
    )


def _auth(config: ESConfig):
    return HTTPBasicAuth(config.username, config.password) if config.username else None


def parse_extra_params(raw: str) -> Dict[str, str]:
    """Parse extra query parameters from either query-string or key=value lines."""
    raw = (raw or "").strip()
    if not raw:
        return {}

    if raw.startswith("?"):
        raw = raw[1:]

    # URL query string style: a=b&c=d
    if "&" in raw and "\n" not in raw:
        return {k: v for k, v in parse_qsl(raw, keep_blank_values=True)}

    params: Dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("?"):
            line = line[1:]
        if "&" in line and "=" in line:
            for key, value in parse_qsl(line, keep_blank_values=True):
                params[key] = value
            continue
        if "=" not in line:
            params[line] = "true"
            continue
        key, value = line.split("=", 1)
        params[key.strip()] = value.strip()
    return params


def normalize_path(path: str) -> str:
    path = (path or "").strip()
    if not path:
        return "/"
    if not path.startswith("/"):
        path = "/" + path
    return path


def _build_url(config: ESConfig, path: str) -> str:
    return f"{config.base_url}{normalize_path(path)}"


def cat_request(config: ESConfig, path: str, params: Optional[Dict[str, str]] = None) -> pd.DataFrame:
    """Call an Elasticsearch CAT endpoint with format=json and return a DataFrame."""
    url = _build_url(config, path)
    merged_params = {"format": "json"}
    if params:
        merged_params.update({k: v for k, v in params.items() if v is not None and v != ""})

    response = requests.get(
        url,
        params=merged_params,
        auth=_auth(config),
        verify=config.verify_tls,
        timeout=config.timeout,
    )
    response.raise_for_status()

    data = response.json()
    if isinstance(data, dict):
        data = [data]
    return pd.DataFrame(data)


def cat_text_request(config: ESConfig, path: str, params: Optional[Dict[str, str]] = None) -> str:
    """Call an Elasticsearch CAT endpoint and return raw text."""
    url = _build_url(config, path)
    response = requests.get(
        url,
        params=params or {},
        auth=_auth(config),
        verify=config.verify_tls,
        timeout=config.timeout,
    )
    response.raise_for_status()
    return response.text


def es_json_request(config: ESConfig, path: str, params: Optional[Dict[str, str]] = None):
    """Call any Elasticsearch JSON endpoint and return decoded JSON."""
    url = _build_url(config, path)
    response = requests.get(
        url,
        params=params or {},
        auth=_auth(config),
        verify=config.verify_tls,
        timeout=config.timeout,
    )
    response.raise_for_status()
    return response.json()


def es_raw_request(
    config: ESConfig,
    method: str,
    path: str,
    params: Optional[Dict[str, str]] = None,
    body_text: str = "",
) -> Dict[str, Any]:
    """Run an editable Dev-Tools-style request and return status, headers, JSON/text, and URL."""
    method = (method or "GET").upper().strip()
    url = _build_url(config, path)
    headers = {"Accept": "application/json"}
    data = None
    json_body = None
    body_text = (body_text or "").strip()
    if body_text:
        try:
            json_body = json.loads(body_text)
            headers["Content-Type"] = "application/json"
        except json.JSONDecodeError:
            data = body_text.encode("utf-8")
            headers["Content-Type"] = "text/plain; charset=utf-8"

    response = requests.request(
        method,
        url,
        params=params or {},
        json=json_body,
        data=data,
        headers=headers,
        auth=_auth(config),
        verify=config.verify_tls,
        timeout=config.timeout,
    )

    parsed_json = None
    try:
        parsed_json = response.json()
    except ValueError:
        parsed_json = None

    return {
        "ok": response.ok,
        "status_code": response.status_code,
        "reason": response.reason,
        "url": response.url,
        "headers": dict(response.headers),
        "text": response.text,
        "json": parsed_json,
        "elapsed_ms": round(response.elapsed.total_seconds() * 1000, 2),
    }


def ensure_columns(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for column in columns:
        if column not in df.columns:
            df[column] = ""
    return df


def to_int_column(df: pd.DataFrame, column: str) -> pd.DataFrame:
    if column in df.columns:
        df[column] = (
            pd.to_numeric(df[column].replace(["", "-", None], "0"), errors="coerce")
            .fillna(0)
            .astype("int64")
        )
    return df


def add_size_columns(df: pd.DataFrame, byte_columns: list[str]) -> pd.DataFrame:
    for column in byte_columns:
        if column in df.columns:
            df = to_int_column(df, column)
            df[f"{column}.mb"] = (df[column] / 1024 / 1024).round(2)
            df[f"{column}.gb"] = (df[column] / 1024 / 1024 / 1024).round(2)
    return df


def coerce_numeric_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Convert columns to numeric when most values are numeric-like."""
    result = df.copy()
    for column in result.columns:
        if result[column].dtype != object:
            continue
        cleaned = (
            result[column]
            .astype(str)
            .str.replace(",", "", regex=False)
            .str.replace("%", "", regex=False)
            .str.strip()
            .replace({"": None, "-": None, "nan": None, "None": None})
        )
        converted = pd.to_numeric(cleaned, errors="coerce")
        non_empty = cleaned.notna().sum()
        if non_empty > 0 and converted.notna().sum() / non_empty >= 0.8:
            result[column] = converted.fillna(0)
    return result


def filter_dataframe(df: pd.DataFrame, search: str) -> pd.DataFrame:
    search = (search or "").strip()
    if not search or df.empty:
        return df
    mask = pd.Series(False, index=df.index)
    for column in df.columns:
        mask = mask | df[column].astype(str).str.contains(search, case=False, na=False)
    return df[mask]


def flatten_dict(data: Any, parent_key: str = "", sep: str = ".") -> Dict[str, Any]:
    """Flatten nested dict/list content into key paths that display well in tables."""
    items: Dict[str, Any] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            new_key = f"{parent_key}{sep}{key}" if parent_key else str(key)
            if isinstance(value, dict):
                items.update(flatten_dict(value, new_key, sep=sep))
            elif isinstance(value, list):
                if all(not isinstance(x, (dict, list)) for x in value):
                    items[new_key] = ", ".join(str(x) for x in value)
                else:
                    items[new_key] = json.dumps(value, ensure_ascii=False)
            else:
                items[new_key] = value
    else:
        items[parent_key or "value"] = data
    return items


def json_to_dataframe(data: Any) -> pd.DataFrame:
    """Best-effort conversion of JSON API responses into a useful table."""
    if data is None:
        return pd.DataFrame()

    if isinstance(data, list):
        rows = [flatten_dict(item) if isinstance(item, dict) else {"value": item} for item in data]
        return pd.DataFrame(rows)

    if isinstance(data, dict):
        # Search response: show hits as records.
        hits = data.get("hits", {}).get("hits") if isinstance(data.get("hits"), dict) else None
        if isinstance(hits, list):
            rows = []
            for hit in hits:
                row = {
                    "_index": hit.get("_index"),
                    "_type": hit.get("_type"),
                    "_id": hit.get("_id"),
                    "_score": hit.get("_score"),
                }
                source = hit.get("_source", {})
                if isinstance(source, dict):
                    row.update(flatten_dict(source))
                else:
                    row["_source"] = source
                rows.append(row)
            return pd.DataFrame(rows)

        # Nodes/index keyed object responses.
        for key_name in ["nodes", "indices"]:
            nested = data.get(key_name)
            if isinstance(nested, dict) and nested:
                rows = []
                for item_id, item in nested.items():
                    row = {f"{key_name[:-1]}_id": item_id}
                    if isinstance(item, dict):
                        row.update(flatten_dict(item))
                    else:
                        row["value"] = item
                    rows.append(row)
                return pd.DataFrame(rows)

        # Object with mostly scalar values.
        if all(not isinstance(v, (dict, list)) for v in data.values()):
            return pd.DataFrame([data])

        # Generic nested object as key-value rows.
        flat = flatten_dict(data)
        return pd.DataFrame([{"property": k, "value": v} for k, v in flat.items()])

    return pd.DataFrame([{"value": data}])


def render_download(df: pd.DataFrame, filename: str) -> None:
    csv_data = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download CSV",
        data=csv_data,
        file_name=filename,
        mime="text/csv",
    )


def render_http_error(error: Exception) -> None:
    if isinstance(error, requests.exceptions.ConnectionError):
        st.error("Could not connect to Elasticsearch. Check the URL and network access.")
    elif isinstance(error, requests.exceptions.SSLError):
        st.error("TLS verification failed. Try disabling TLS verification for self-signed certificates.")
    elif isinstance(error, requests.exceptions.HTTPError):
        status_code = error.response.status_code if error.response is not None else "unknown"
        st.error(f"Elasticsearch returned HTTP error: {status_code}")
        try:
            st.code(error.response.text)
        except Exception:
            st.code(str(error))
    else:
        st.error("Unexpected error.")
        st.code(str(error))
