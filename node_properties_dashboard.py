from __future__ import annotations

from typing import Any, Dict, Iterable, List

import pandas as pd
import streamlit as st

from dev_tools import render_editable_dev_tools
from es_client import ESConfig, cat_request, es_json_request, flatten_dict, filter_dataframe, render_http_error


CAT_NODE_COLUMNS = ",".join(
    [
        "id",
        "ip",
        "host",
        "name",
        "node.role",
        "master",
        "heap.percent",
        "ram.percent",
        "cpu",
        "load_1m",
        "load_5m",
        "load_15m",
        "disk.used_percent",
        "disk.used",
        "disk.avail",
        "disk.total",
        "uptime",
        "version",
        "jdk",
        "file_desc.percent",
    ]
)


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


def _thread_pool_totals(stats: Dict[str, Any]) -> Dict[str, int]:
    totals = {"active": 0, "queue": 0, "rejected": 0, "completed": 0}
    for pool in (stats.get("thread_pool") or {}).values():
        if not isinstance(pool, dict):
            continue
        for key in totals:
            totals[key] += int(_to_num(pool.get(key)))
    return totals


def build_node_table(info: Dict[str, Any], stats: Dict[str, Any], cat_nodes: pd.DataFrame, allocation: pd.DataFrame) -> pd.DataFrame:
    cat_by_name = {}
    if isinstance(cat_nodes, pd.DataFrame) and not cat_nodes.empty and "name" in cat_nodes.columns:
        cat_by_name = {str(row.get("name")): row.to_dict() for _, row in cat_nodes.iterrows()}

    alloc_by_name = {}
    if isinstance(allocation, pd.DataFrame) and not allocation.empty and "node" in allocation.columns:
        alloc_by_name = {str(row.get("node")): row.to_dict() for _, row in allocation.iterrows()}

    rows: List[Dict[str, Any]] = []
    for node_id, node_info in (info.get("nodes") or {}).items():
        name = node_info.get("name", node_id)
        node_stats = (stats.get("nodes") or {}).get(node_id, {})
        cat = cat_by_name.get(str(name), {})
        alloc = alloc_by_name.get(str(name), {})
        tp = _thread_pool_totals(node_stats)
        rows.append(
            {
                "node_id": node_id,
                "name": name,
                "ip": node_info.get("ip", cat.get("ip", "")),
                "host": node_info.get("host", cat.get("host", "")),
                "transport_address": node_info.get("transport_address", ""),
                "roles": ", ".join(node_info.get("roles", [])),
                "cat_role": cat.get("node.role", ""),
                "master": cat.get("master", ""),
                "version": node_info.get("version", cat.get("version", "")),
                "build_hash": node_info.get("build_hash", ""),
                "jvm_version": _nested(node_info, "jvm.version", cat.get("jdk", "")),
                "available_processors": _nested(node_info, "os.available_processors", ""),
                "plugins": len(node_info.get("plugins") or []),
                "modules": len(node_info.get("modules") or []),
                "attributes": len(node_info.get("attributes") or {}),
                "uptime": cat.get("uptime", ""),
                "heap.percent": cat.get("heap.percent", _nested(node_stats, "jvm.mem.heap_used_percent", "")),
                "ram.percent": cat.get("ram.percent", _nested(node_stats, "os.mem.used_percent", "")),
                "cpu": cat.get("cpu", _nested(node_stats, "os.cpu.percent", "")),
                "load_1m": cat.get("load_1m", _nested(node_stats, "os.cpu.load_average.1m", "")),
                "load_5m": cat.get("load_5m", _nested(node_stats, "os.cpu.load_average.5m", "")),
                "load_15m": cat.get("load_15m", _nested(node_stats, "os.cpu.load_average.15m", "")),
                "disk.used_percent": cat.get("disk.used_percent", ""),
                "disk.used": cat.get("disk.used", ""),
                "disk.avail": cat.get("disk.avail", _nested(node_stats, "fs.total.available_in_bytes", "")),
                "disk.total": cat.get("disk.total", _nested(node_stats, "fs.total.total_in_bytes", "")),
                "allocation.shards": alloc.get("shards", ""),
                "allocation.disk.percent": alloc.get("disk.percent", ""),
                "file_desc.percent": cat.get("file_desc.percent", ""),
                "open_file_descriptors": _nested(node_stats, "process.open_file_descriptors", ""),
                "max_file_descriptors": _nested(node_stats, "process.max_file_descriptors", ""),
                "jvm.heap.max": _nested(node_stats, "jvm.mem.heap_max_in_bytes", ""),
                "jvm.threads.count": _nested(node_stats, "jvm.threads.count", ""),
                "indices.docs.count": _nested(node_stats, "indices.docs.count", ""),
                "indices.docs.deleted": _nested(node_stats, "indices.docs.deleted", ""),
                "indices.store.size": _nested(node_stats, "indices.store.size_in_bytes", ""),
                "indices.indexing.total": _nested(node_stats, "indices.indexing.index_total", ""),
                "indices.search.query.total": _nested(node_stats, "indices.search.query_total", ""),
                "indices.segments.count": _nested(node_stats, "indices.segments.count", ""),
                "http.current_open": _nested(node_stats, "http.current_open", ""),
                "transport.rx.bytes": _nested(node_stats, "transport.rx_size_in_bytes", ""),
                "transport.tx.bytes": _nested(node_stats, "transport.tx_size_in_bytes", ""),
                "breaker.fielddata.estimated": _nested(node_stats, "breakers.fielddata.estimated_size_in_bytes", ""),
                "breaker.request.estimated": _nested(node_stats, "breakers.request.estimated_size_in_bytes", ""),
                "thread_pool.active.total": tp["active"],
                "thread_pool.queue.total": tp["queue"],
                "thread_pool.rejected.total": tp["rejected"],
                "thread_pool.completed.total": tp["completed"],
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    numeric_cols = [
        "heap.percent",
        "ram.percent",
        "cpu",
        "load_1m",
        "load_5m",
        "load_15m",
        "disk.used_percent",
        "disk.used",
        "disk.avail",
        "disk.total",
        "allocation.shards",
        "allocation.disk.percent",
        "file_desc.percent",
        "open_file_descriptors",
        "max_file_descriptors",
        "jvm.heap.max",
        "jvm.threads.count",
        "indices.docs.count",
        "indices.docs.deleted",
        "indices.store.size",
        "indices.indexing.total",
        "indices.search.query.total",
        "indices.segments.count",
        "http.current_open",
        "transport.rx.bytes",
        "transport.tx.bytes",
        "breaker.fielddata.estimated",
        "breaker.request.estimated",
        "thread_pool.active.total",
        "thread_pool.queue.total",
        "thread_pool.rejected.total",
        "thread_pool.completed.total",
    ]
    df = _coerce_numeric(df, numeric_cols)
    for col in ["disk.used", "disk.avail", "disk.total", "jvm.heap.max", "indices.store.size", "transport.rx.bytes", "transport.tx.bytes", "breaker.fielddata.estimated", "breaker.request.estimated"]:
        if col in df.columns:
            df[f"{col}.human"] = df[col].apply(_bytes_fmt)
    return df.fillna("")


def fetch_node_properties(config: ESConfig) -> Dict[str, Any]:
    info = es_json_request(config, "/_nodes", {})
    stats = es_json_request(config, "/_nodes/stats/os,process,jvm,fs,thread_pool,transport,http,indices,breaker", {})
    cat_nodes = cat_request(config, "/_cat/nodes", {"h": CAT_NODE_COLUMNS, "bytes": "b", "full_id": "true"})
    allocation = cat_request(config, "/_cat/allocation", {"h": "shards,disk.indices,disk.used,disk.avail,disk.total,disk.percent,host,ip,node", "bytes": "b"})
    table = build_node_table(info, stats, cat_nodes, allocation)
    return {"info": info, "stats": stats, "cat_nodes": cat_nodes, "allocation": allocation, "table": table}


def render_node_detail(data: Dict[str, Any], node_name: str) -> None:
    table: pd.DataFrame = data.get("table", pd.DataFrame())
    if table.empty:
        return
    selected = table[table["name"].astype(str) == node_name]
    if selected.empty:
        return
    row = selected.iloc[0].to_dict()
    node_id = row.get("node_id")
    node_info = (data.get("info", {}).get("nodes") or {}).get(node_id, {})
    node_stats = (data.get("stats", {}).get("nodes") or {}).get(node_id, {})

    st.subheader(f"Node detail: {node_name}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Heap", f"{_to_num(row.get('heap.percent')):g}%")
    c2.metric("RAM", f"{_to_num(row.get('ram.percent')):g}%")
    c3.metric("CPU", f"{_to_num(row.get('cpu')):g}%")
    c4.metric("Disk used", f"{_to_num(row.get('disk.used_percent')):g}%")

    tabs = st.tabs(["Overview", "Node info", "Node stats", "Attributes", "Plugins", "Thread pools"])
    with tabs[0]:
        st.dataframe(pd.DataFrame([row]), use_container_width=True, hide_index=True)
    with tabs[1]:
        kv = _kv_table(node_info)
        search = st.text_input("Search node info", key="node_props_info_search")
        st.dataframe(filter_dataframe(kv, search), use_container_width=True, hide_index=True)
    with tabs[2]:
        kv = _kv_table(node_stats)
        search = st.text_input("Search node stats", key="node_props_stats_search")
        st.dataframe(filter_dataframe(kv, search), use_container_width=True, hide_index=True)
    with tabs[3]:
        attrs = node_info.get("attributes") or {}
        if attrs:
            st.dataframe(pd.DataFrame([{"attribute": k, "value": v} for k, v in attrs.items()]), use_container_width=True, hide_index=True)
        else:
            st.info("No custom node attributes returned.")
    with tabs[4]:
        plugins = node_info.get("plugins") or []
        modules = node_info.get("modules") or []
        st.markdown("**Plugins**")
        st.dataframe(pd.DataFrame(plugins), use_container_width=True, hide_index=True)
        st.markdown("**Modules**")
        st.dataframe(pd.DataFrame(modules), use_container_width=True, hide_index=True)
    with tabs[5]:
        pools = node_stats.get("thread_pool") or {}
        rows = []
        for name, values in pools.items():
            if isinstance(values, dict):
                row = {"thread_pool": name}
                row.update(values)
                rows.append(row)
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render(config: ESConfig) -> None:
    st.header("Node Properties Dashboard")
    st.caption("Detailed node-level view from `_nodes`, `_nodes/stats`, `_cat/nodes`, and `_cat/allocation`.")

    result_key = "node_properties_last_result"
    run = st.button("Run node properties APIs", type="primary")
    if run:
        try:
            with st.spinner("Collecting node properties..."):
                st.session_state[result_key] = fetch_node_properties(config)
        except Exception as error:
            render_http_error(error)

    if result_key not in st.session_state:
        st.info("Click **Run node properties APIs** to load node-level details. Results are kept temporarily in this session until you run again.")
    else:
        data = st.session_state[result_key]
        table: pd.DataFrame = data.get("table", pd.DataFrame())
        if table.empty:
            st.warning("No node properties returned.")
        else:
            st.caption("Showing the last temporary node result saved in this session. Click **Run node properties APIs** to update it.")
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Nodes", f"{len(table):,}")
            master_name = "-"
            if "master" in table.columns and "name" in table.columns:
                masters = table[table["master"].astype(str) == "*"]
                if not masters.empty:
                    master_name = str(masters.iloc[0]["name"])
            c2.metric("Master", master_name)
            c3.metric("Avg heap", f"{table['heap.percent'].mean():.1f}%" if "heap.percent" in table else "-")
            c4.metric("Avg CPU", f"{table['cpu'].mean():.1f}%" if "cpu" in table else "-")
            c5.metric("Thread rejections", f"{int(table.get('thread_pool.rejected.total', pd.Series([0])).sum()):,}")

            st.subheader("Node pressure")
            chart_cols = [col for col in ["heap.percent", "ram.percent", "cpu", "disk.used_percent"] if col in table.columns]
            if chart_cols:
                st.bar_chart(table.set_index("name")[chart_cols])

            st.subheader("Node inventory")
            search = st.text_input("Search nodes", key="node_props_table_search")
            filtered = filter_dataframe(table, search)
            st.dataframe(filtered, use_container_width=True, hide_index=True)
            st.download_button("Download node properties CSV", filtered.to_csv(index=False).encode("utf-8"), "node_properties.csv", "text/csv")

            selected_node = st.selectbox("Select node for details", table["name"].astype(str).tolist(), key="node_props_selected_node")
            render_node_detail(data, selected_node)

    render_editable_dev_tools(
        config=config,
        key_prefix="node_properties",
        default_method="GET",
        default_path="/_nodes/stats/os,process,jvm,fs,thread_pool,transport,http,indices,breaker",
        default_params={},
        default_body="",
    )
