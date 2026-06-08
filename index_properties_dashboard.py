from __future__ import annotations

from typing import Any, Dict, Iterable, List, Tuple

import pandas as pd
import streamlit as st

from dev_tools import render_editable_dev_tools
from es_client import ESConfig, cat_request, es_json_request, flatten_dict, filter_dataframe, quote_path_value, render_http_error


CAT_INDEX_COLUMNS = "health,status,index,uuid,pri,rep,docs.count,docs.deleted,store.size,pri.store.size"
CAT_SHARD_COLUMNS = "index,shard,prirep,state,docs,store,ip,node,unassigned.reason"


def _nested(data: Dict[str, Any], path: str, default: Any = "") -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def _to_num(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").replace("%", "")
    if text in {"", "-", "None", "nan"}:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _bytes_fmt(value: Any) -> str:
    num = _to_num(value)
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    idx = 0
    while num >= 1024 and idx < len(units) - 1:
        num /= 1024
        idx += 1
    if idx == 0:
        return f"{int(num):,} {units[idx]}"
    return f"{num:,.2f} {units[idx]}"


def _coerce_numeric(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    result = df.copy()
    for col in columns:
        if col in result.columns:
            result[col] = pd.to_numeric(
                result[col].astype(str).str.replace(",", "", regex=False).str.replace("%", "", regex=False).replace({"": "0", "-": "0"}),
                errors="coerce",
            ).fillna(0)
    return result


def _kv_table(data: Dict[str, Any]) -> pd.DataFrame:
    flat = flatten_dict(data)
    return pd.DataFrame([{"property": key, "value": value} for key, value in flat.items()])


def _walk_properties(props: Dict[str, Any], prefix: str = "") -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for name, definition in props.items():
        path = f"{prefix}.{name}" if prefix else name
        if not isinstance(definition, dict):
            rows.append({"field": path, "type": "unknown", "details": definition})
            continue
        rows.append(
            {
                "field": path,
                "type": definition.get("type", "object" if "properties" in definition else "unknown"),
                "analyzer": definition.get("analyzer", ""),
                "search_analyzer": definition.get("search_analyzer", ""),
                "doc_values": definition.get("doc_values", ""),
                "index": definition.get("index", ""),
            }
        )
        if isinstance(definition.get("properties"), dict):
            rows.extend(_walk_properties(definition["properties"], path))
        if isinstance(definition.get("fields"), dict):
            rows.extend(_walk_properties(definition["fields"], path))
    return rows


def mapping_fields(mapping_for_index: Dict[str, Any]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    mappings = mapping_for_index.get("mappings", {}) if isinstance(mapping_for_index, dict) else {}
    for type_name, type_mapping in mappings.items():
        if not isinstance(type_mapping, dict):
            continue
        props = type_mapping.get("properties", {})
        if isinstance(props, dict):
            for row in _walk_properties(props):
                row["type_name"] = type_name
                rows.append(row)
    return pd.DataFrame(rows)


def build_index_table(stats: Dict[str, Any], cat_indices: pd.DataFrame, shards: pd.DataFrame) -> pd.DataFrame:
    cat_by_index = {}
    if isinstance(cat_indices, pd.DataFrame) and not cat_indices.empty and "index" in cat_indices.columns:
        cat_by_index = {str(row.get("index")): row.to_dict() for _, row in cat_indices.iterrows()}

    shard_counts = pd.DataFrame()
    if isinstance(shards, pd.DataFrame) and not shards.empty and "index" in shards.columns:
        sh = shards.copy()
        shard_counts = sh.groupby("index").agg(
            shards=("shard", "count"),
            started=("state", lambda s: (s.astype(str).str.upper() == "STARTED").sum()),
            initializing=("state", lambda s: (s.astype(str).str.upper() == "INITIALIZING").sum()),
            relocating=("state", lambda s: (s.astype(str).str.upper() == "RELOCATING").sum()),
            unassigned=("state", lambda s: (s.astype(str).str.upper() == "UNASSIGNED").sum()),
            nodes=("node", lambda s: len(set(str(x) for x in s if str(x) not in {"", "-"}))),
        ).reset_index()

    rows: List[Dict[str, Any]] = []
    for index_name, index_stats in (stats.get("indices") or {}).items():
        total = index_stats.get("total", {}) or {}
        primaries = index_stats.get("primaries", {}) or {}
        cat = cat_by_index.get(str(index_name), {})
        rows.append(
            {
                "index": index_name,
                "health": cat.get("health", ""),
                "status": cat.get("status", ""),
                "uuid": cat.get("uuid", ""),
                "pri": cat.get("pri", ""),
                "rep": cat.get("rep", ""),
                "docs.count": _nested(total, "docs.count", cat.get("docs.count", "")),
                "docs.deleted": _nested(total, "docs.deleted", cat.get("docs.deleted", "")),
                "store.size": _nested(total, "store.size_in_bytes", cat.get("store.size", "")),
                "primary.store.size": _nested(primaries, "store.size_in_bytes", cat.get("pri.store.size", "")),
                "segments.count": _nested(total, "segments.count", ""),
                "segments.memory": _nested(total, "segments.memory_in_bytes", ""),
                "indexing.index_total": _nested(total, "indexing.index_total", ""),
                "indexing.index_time_ms": _nested(total, "indexing.index_time_in_millis", ""),
                "indexing.delete_total": _nested(total, "indexing.delete_total", ""),
                "search.query_total": _nested(total, "search.query_total", ""),
                "search.query_time_ms": _nested(total, "search.query_time_in_millis", ""),
                "search.fetch_total": _nested(total, "search.fetch_total", ""),
                "get.total": _nested(total, "get.total", ""),
                "get.time_ms": _nested(total, "get.time_in_millis", ""),
                "refresh.total": _nested(total, "refresh.total", ""),
                "refresh.time_ms": _nested(total, "refresh.total_time_in_millis", ""),
                "flush.total": _nested(total, "flush.total", ""),
                "flush.time_ms": _nested(total, "flush.total_time_in_millis", ""),
                "merge.total": _nested(total, "merges.total", ""),
                "merge.time_ms": _nested(total, "merges.total_time_in_millis", ""),
                "fielddata.memory": _nested(total, "fielddata.memory_size_in_bytes", ""),
                "fielddata.evictions": _nested(total, "fielddata.evictions", ""),
                "query_cache.memory": _nested(total, "query_cache.memory_size_in_bytes", ""),
                "query_cache.evictions": _nested(total, "query_cache.evictions", ""),
                "request_cache.memory": _nested(total, "request_cache.memory_size_in_bytes", ""),
                "request_cache.evictions": _nested(total, "request_cache.evictions", ""),
                "translog.operations": _nested(total, "translog.operations", ""),
                "translog.size": _nested(total, "translog.size_in_bytes", ""),
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    if not shard_counts.empty:
        df = df.merge(shard_counts, on="index", how="left")

    numeric_cols = [
        "pri",
        "rep",
        "docs.count",
        "docs.deleted",
        "store.size",
        "primary.store.size",
        "segments.count",
        "segments.memory",
        "indexing.index_total",
        "indexing.index_time_ms",
        "indexing.delete_total",
        "search.query_total",
        "search.query_time_ms",
        "search.fetch_total",
        "get.total",
        "get.time_ms",
        "refresh.total",
        "refresh.time_ms",
        "flush.total",
        "flush.time_ms",
        "merge.total",
        "merge.time_ms",
        "fielddata.memory",
        "fielddata.evictions",
        "query_cache.memory",
        "query_cache.evictions",
        "request_cache.memory",
        "request_cache.evictions",
        "translog.operations",
        "translog.size",
        "shards",
        "started",
        "initializing",
        "relocating",
        "unassigned",
        "nodes",
    ]
    df = _coerce_numeric(df, numeric_cols)
    for col in ["store.size", "primary.store.size", "segments.memory", "fielddata.memory", "query_cache.memory", "request_cache.memory", "translog.size"]:
        if col in df.columns:
            df[f"{col}.human"] = df[col].apply(_bytes_fmt)
    return df.fillna("")


def fetch_index_properties(config: ESConfig, index_pattern: str) -> Dict[str, Any]:
    pattern = (index_pattern or "_all").strip()
    safe_pattern = quote_path_value(pattern)
    stats = es_json_request(config, f"/{safe_pattern}/_stats", {"level": "indices"})
    settings = es_json_request(config, f"/{safe_pattern}/_settings", {})
    mappings = es_json_request(config, f"/{safe_pattern}/_mapping", {})
    cat_indices = cat_request(config, f"/_cat/indices/{safe_pattern}", {"h": CAT_INDEX_COLUMNS, "bytes": "b", "s": "store.size:desc"})
    shards = cat_request(config, f"/_cat/shards/{safe_pattern}", {"h": CAT_SHARD_COLUMNS, "bytes": "b"})
    table = build_index_table(stats, cat_indices, shards)
    return {"pattern": pattern, "stats": stats, "settings": settings, "mappings": mappings, "cat_indices": cat_indices, "shards": shards, "table": table}


def render_index_detail(data: Dict[str, Any], index_name: str) -> None:
    table: pd.DataFrame = data.get("table", pd.DataFrame())
    if table.empty:
        return
    selected = table[table["index"].astype(str) == index_name]
    if selected.empty:
        return
    row = selected.iloc[0].to_dict()
    stats_for_index = (data.get("stats", {}).get("indices") or {}).get(index_name, {})
    settings_for_index = (data.get("settings", {}) or {}).get(index_name, {})
    mapping_for_index = (data.get("mappings", {}) or {}).get(index_name, {})
    shards = data.get("shards", pd.DataFrame())
    shards_for_index = shards[shards["index"].astype(str) == index_name] if isinstance(shards, pd.DataFrame) and not shards.empty and "index" in shards.columns else pd.DataFrame()

    st.subheader(f"Index detail: {index_name}")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Health", str(row.get("health", "-")).upper())
    c2.metric("Docs", f"{int(_to_num(row.get('docs.count'))):,}")
    c3.metric("Deleted", f"{int(_to_num(row.get('docs.deleted'))):,}")
    c4.metric("Store", _bytes_fmt(row.get("store.size")))
    c5.metric("Unassigned", f"{int(_to_num(row.get('unassigned'))):,}")

    tabs = st.tabs(["Overview", "Stats", "Settings", "Mapping", "Fields", "Shards"])
    with tabs[0]:
        st.dataframe(pd.DataFrame([row]), use_container_width=True, hide_index=True)
    with tabs[1]:
        kv = _kv_table(stats_for_index)
        search = st.text_input("Search index stats", key="index_props_stats_search")
        st.dataframe(filter_dataframe(kv, search), use_container_width=True, hide_index=True)
    with tabs[2]:
        kv = _kv_table(settings_for_index)
        search = st.text_input("Search index settings", key="index_props_settings_search")
        st.dataframe(filter_dataframe(kv, search), use_container_width=True, hide_index=True)
    with tabs[3]:
        st.json(mapping_for_index)
    with tabs[4]:
        fields = mapping_fields(mapping_for_index)
        if fields.empty:
            st.info("No mapping fields returned for this index.")
        else:
            type_counts = fields["type"].astype(str).value_counts().reset_index()
            type_counts.columns = ["field_type", "count"]
            st.bar_chart(type_counts.set_index("field_type"))
            search = st.text_input("Search fields", key="index_props_fields_search")
            st.dataframe(filter_dataframe(fields, search), use_container_width=True, hide_index=True)
    with tabs[5]:
        st.dataframe(shards_for_index, use_container_width=True, hide_index=True)


def render(config: ESConfig) -> None:
    st.header("Index Properties Dashboard")
    st.caption("Detailed index-level view from `_stats`, `_settings`, `_mapping`, `_cat/indices`, and `_cat/shards`.")

    result_key = "index_properties_last_result"
    with st.expander("Request options", expanded=True):
        index_pattern = st.text_input("Index pattern", value="_all", placeholder="Example: logstash-* or .kibana*", key="index_props_pattern")
    run = st.button("Run index properties APIs", type="primary")
    if run:
        try:
            with st.spinner("Collecting index properties..."):
                st.session_state[result_key] = fetch_index_properties(config, index_pattern)
        except Exception as error:
            render_http_error(error)

    if result_key not in st.session_state:
        st.info("Click **Run index properties APIs** to load index-level details. Results are kept temporarily in this session until you run again.")
    else:
        data = st.session_state[result_key]
        table: pd.DataFrame = data.get("table", pd.DataFrame())
        if table.empty:
            st.warning("No index properties returned.")
        else:
            st.caption("Showing the last temporary index result saved in this session. Click **Run index properties APIs** to update it.")
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Indices", f"{len(table):,}")
            c2.metric("Docs", f"{int(table.get('docs.count', pd.Series([0])).sum()):,}")
            c3.metric("Deleted docs", f"{int(table.get('docs.deleted', pd.Series([0])).sum()):,}")
            c4.metric("Store", _bytes_fmt(table.get("store.size", pd.Series([0])).sum()))
            c5.metric("Unassigned", f"{int(table.get('unassigned', pd.Series([0])).sum()):,}")

            left, right = st.columns(2)
            with left:
                st.subheader("Index health")
                if "health" in table.columns:
                    health_counts = table["health"].astype(str).str.upper().value_counts().reset_index()
                    health_counts.columns = ["health", "count"]
                    st.bar_chart(health_counts.set_index("health"))
            with right:
                st.subheader("Top indices by store size")
                st.bar_chart(table.sort_values("store.size", ascending=False).head(20).set_index("index")["store.size"])

            st.subheader("Index inventory")
            search = st.text_input("Search indices", key="index_props_table_search")
            filtered = filter_dataframe(table, search)
            st.dataframe(filtered, use_container_width=True, hide_index=True)
            st.download_button("Download index properties CSV", filtered.to_csv(index=False).encode("utf-8"), "index_properties.csv", "text/csv")

            selected_index = st.selectbox("Select index for details", table["index"].astype(str).tolist(), key="index_props_selected_index")
            render_index_detail(data, selected_index)

    safe_pattern = quote_path_value((st.session_state.get("index_props_pattern") or "_all").strip())
    render_editable_dev_tools(
        config=config,
        key_prefix="index_properties",
        default_method="GET",
        default_path=f"/{safe_pattern}/_stats",
        default_params={"level": "indices"},
        default_body="",
    )
