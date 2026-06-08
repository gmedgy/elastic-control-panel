from __future__ import annotations

from collections import Counter, defaultdict
from html import escape
from typing import Any, Dict, Iterable, List, Tuple

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

try:
    from pyvis.network import Network
except Exception:  # pragma: no cover - handled at runtime in Streamlit
    Network = None

from es_client import ESConfig, cat_request, es_json_request, render_http_error


NODE_COLUMNS = ",".join(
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
        "fielddata.memory_size",
        "fielddata.evictions",
        "query_cache.memory_size",
        "query_cache.evictions",
        "request_cache.memory_size",
        "request_cache.evictions",
        "search.open_contexts",
        "search.query_current",
        "search.fetch_current",
        "indexing.index_current",
        "indexing.index_failed",
        "segments.count",
    ]
)

ALLOCATION_COLUMNS = "shards,disk.indices,disk.used,disk.avail,disk.total,disk.percent,host,ip,node"
INDEX_COLUMNS = "health,status,index,uuid,pri,rep,docs.count,docs.deleted,store.size,pri.store.size"
SHARD_COLUMNS = "index,shard,prirep,state,docs,store,ip,node,unassigned.reason"
MASTER_COLUMNS = "id,host,ip,node"
THREAD_POOL_COLUMNS = "node_name,name,active,queue,rejected,completed"
RECOVERY_COLUMNS = "index,shard,time,type,stage,source_host,target_host,repository,snapshot,files_percent,bytes_percent,translog_ops_percent"

STATUS_WEIGHT = {"green": 0, "yellow": 25, "red": 65}


# -----------------------------
# Generic helpers
# -----------------------------

def _safe_str(value: Any, default: str = "-") -> str:
    if value is None:
        return default
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none"}:
        return default
    return text


def _to_num(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").replace("%", "")
    if text in {"", "-"}:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_num(value, default))


def _nested(data: Dict[str, Any], path: str, default: Any = None) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def _bytes_fmt(num: Any) -> str:
    value = _to_num(num)
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    idx = 0
    while value >= 1024 and idx < len(units) - 1:
        value /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(value):,} {units[idx]}"
    return f"{value:,.2f} {units[idx]}"


def _df(data: Iterable[Dict[str, Any]]) -> pd.DataFrame:
    frame = pd.DataFrame(list(data))
    if frame.empty:
        return frame
    return frame.fillna("")


def _coerce_columns(df: pd.DataFrame, numeric_names: Iterable[str]) -> pd.DataFrame:
    result = df.copy()
    for col in numeric_names:
        if col in result.columns:
            result[col] = pd.to_numeric(
                result[col].astype(str).str.replace(",", "", regex=False).str.replace("%", "", regex=False).replace({"": "0", "-": "0"}),
                errors="coerce",
            ).fillna(0)
    return result


def _health_color(status: str) -> str:
    status = _safe_str(status).lower()
    return {"green": "#19ff8f", "yellow": "#ffd166", "red": "#ff375f"}.get(status, "#7dd3fc")


def _status_label(status: str) -> str:
    status = _safe_str(status).upper()
    return status if status != "-" else "UNKNOWN"


# -----------------------------
# Elasticsearch data collection
# -----------------------------

@st.cache_data(ttl=20, show_spinner=False)
def fetch_monitor_data(config: ESConfig, deep_stats: bool) -> Dict[str, Any]:
    """Collect multiple API responses for the combined health monitor."""
    health = es_json_request(config, "/_cluster/health", {"level": "indices"})

    nodes = cat_request(config, "/_cat/nodes", {"h": NODE_COLUMNS, "bytes": "b", "full_id": "true"})
    allocation = cat_request(config, "/_cat/allocation", {"h": ALLOCATION_COLUMNS, "bytes": "b"})
    indices = cat_request(config, "/_cat/indices", {"h": INDEX_COLUMNS, "bytes": "b", "s": "store.size:desc"})
    shards = cat_request(config, "/_cat/shards", {"h": SHARD_COLUMNS, "bytes": "b"})
    master = cat_request(config, "/_cat/master", {"h": MASTER_COLUMNS})

    # Best-effort optional CAT calls. Some clusters restrict tasks/recovery/thread-pool or have version-specific columns.
    optional: Dict[str, pd.DataFrame] = {}
    optional_errors: Dict[str, str] = {}
    for key, path, params in [
        ("pending_tasks", "/_cat/pending_tasks", {"format": "json", "time": "ms"}),
        ("tasks", "/_cat/tasks", {"format": "json", "time": "ms"}),
        ("thread_pool", "/_cat/thread_pool", {"h": THREAD_POOL_COLUMNS}),
        ("recovery", "/_cat/recovery", {"h": RECOVERY_COLUMNS, "bytes": "b", "time": "ms"}),
    ]:
        try:
            optional[key] = cat_request(config, path, params)
        except Exception as exc:  # keep the overall monitor usable
            optional_errors[key] = str(exc)
            optional[key] = pd.DataFrame()

    nodes_stats = {}
    nodes_stats_error = ""
    if deep_stats:
        try:
            nodes_stats = es_json_request(
                config,
                "/_nodes/stats/os,process,jvm,fs,thread_pool,transport,http,indices,breaker",
                {},
            )
        except Exception as exc:
            nodes_stats_error = str(exc)

    return {
        "health": health,
        "nodes": nodes,
        "allocation": allocation,
        "indices": indices,
        "shards": shards,
        "master": master,
        "pending_tasks": optional["pending_tasks"],
        "tasks": optional["tasks"],
        "thread_pool": optional["thread_pool"],
        "recovery": optional["recovery"],
        "optional_errors": optional_errors,
        "nodes_stats": nodes_stats,
        "nodes_stats_error": nodes_stats_error,
    }


def enrich_node_table(nodes: pd.DataFrame, allocation: pd.DataFrame, shards: pd.DataFrame, nodes_stats: Dict[str, Any]) -> pd.DataFrame:
    result = nodes.copy()
    if result.empty:
        return result

    result = _coerce_columns(
        result,
        [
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
            "file_desc.percent",
            "fielddata.evictions",
            "query_cache.evictions",
            "request_cache.evictions",
            "search.open_contexts",
            "search.query_current",
            "search.fetch_current",
            "indexing.index_current",
            "indexing.index_failed",
            "segments.count",
        ],
    )

    if not allocation.empty and "node" in allocation.columns:
        alloc = allocation.copy()
        alloc = _coerce_columns(alloc, ["shards", "disk.indices", "disk.used", "disk.avail", "disk.total", "disk.percent"])
        alloc = alloc.rename(
            columns={
                "shards": "allocated.shards",
                "disk.indices": "allocated.disk.indices",
                "disk.percent": "allocated.disk.percent",
            }
        )
        result = result.merge(
            alloc[[c for c in ["node", "allocated.shards", "allocated.disk.indices", "allocated.disk.percent"] if c in alloc.columns]],
            left_on="name",
            right_on="node",
            how="left",
            suffixes=("", ".alloc"),
        )
        if "node.alloc" in result.columns:
            result = result.drop(columns=["node.alloc"])

    if not shards.empty and "node" in shards.columns:
        sh = shards.copy()
        sh["state"] = sh.get("state", "").astype(str)
        shard_counts = sh.groupby("node").agg(
            total_shards=("index", "count"),
            primary_shards=("prirep", lambda s: (s.astype(str) == "p").sum()),
            replica_shards=("prirep", lambda s: (s.astype(str) == "r").sum()),
            initializing_shards=("state", lambda s: (s.astype(str).str.upper() == "INITIALIZING").sum()),
            relocating_shards=("state", lambda s: (s.astype(str).str.upper() == "RELOCATING").sum()),
        ).reset_index()
        result = result.merge(shard_counts, left_on="name", right_on="node", how="left", suffixes=("", ".shards"))
        if "node.shards" in result.columns:
            result = result.drop(columns=["node.shards"])

    if nodes_stats and "nodes" in nodes_stats:
        stat_rows = []
        for node_id, stat in nodes_stats.get("nodes", {}).items():
            thread_pool = stat.get("thread_pool", {}) or {}
            rejected_total = 0
            active_total = 0
            queue_total = 0
            for pool in thread_pool.values():
                if isinstance(pool, dict):
                    rejected_total += _to_int(pool.get("rejected"))
                    active_total += _to_int(pool.get("active"))
                    queue_total += _to_int(pool.get("queue"))

            stat_rows.append(
                {
                    "name": _nested(stat, "name", ""),
                    "node_id.full": node_id,
                    "jvm.heap.used.percent": _nested(stat, "jvm.mem.heap_used_percent", ""),
                    "jvm.heap.max": _nested(stat, "jvm.mem.heap_max_in_bytes", ""),
                    "os.cpu.percent": _nested(stat, "os.cpu.percent", ""),
                    "os.mem.used.percent": _nested(stat, "os.mem.used_percent", ""),
                    "process.open_fds": _nested(stat, "process.open_file_descriptors", ""),
                    "process.max_fds": _nested(stat, "process.max_file_descriptors", ""),
                    "fs.available": _nested(stat, "fs.total.available_in_bytes", ""),
                    "fs.free": _nested(stat, "fs.total.free_in_bytes", ""),
                    "fs.total": _nested(stat, "fs.total.total_in_bytes", ""),
                    "transport.rx.bytes": _nested(stat, "transport.rx_size_in_bytes", ""),
                    "transport.tx.bytes": _nested(stat, "transport.tx_size_in_bytes", ""),
                    "http.current_open": _nested(stat, "http.current_open", ""),
                    "breaker.fielddata.estimated": _nested(stat, "breakers.fielddata.estimated_size_in_bytes", ""),
                    "breaker.request.estimated": _nested(stat, "breakers.request.estimated_size_in_bytes", ""),
                    "indices.docs.count": _nested(stat, "indices.docs.count", ""),
                    "indices.docs.deleted": _nested(stat, "indices.docs.deleted", ""),
                    "indices.store.size": _nested(stat, "indices.store.size_in_bytes", ""),
                    "indices.indexing.total": _nested(stat, "indices.indexing.index_total", ""),
                    "indices.search.query.total": _nested(stat, "indices.search.query_total", ""),
                    "indices.segments.count": _nested(stat, "indices.segments.count", ""),
                    "thread_pool.active.total": active_total,
                    "thread_pool.queue.total": queue_total,
                    "thread_pool.rejected.total": rejected_total,
                }
            )
        stat_df = _df(stat_rows)
        if not stat_df.empty:
            stat_df = _coerce_columns(
                stat_df,
                [
                    "jvm.heap.used.percent",
                    "jvm.heap.max",
                    "os.cpu.percent",
                    "os.mem.used.percent",
                    "process.open_fds",
                    "process.max_fds",
                    "fs.available",
                    "fs.free",
                    "fs.total",
                    "transport.rx.bytes",
                    "transport.tx.bytes",
                    "http.current_open",
                    "breaker.fielddata.estimated",
                    "breaker.request.estimated",
                    "indices.docs.count",
                    "indices.docs.deleted",
                    "indices.store.size",
                    "indices.indexing.total",
                    "indices.search.query.total",
                    "indices.segments.count",
                    "thread_pool.active.total",
                    "thread_pool.queue.total",
                    "thread_pool.rejected.total",
                ],
            )
            result = result.merge(stat_df, on="name", how="left")

    # Friendly formatted columns for tables/tooltips.
    for byte_col in [
        "disk.used",
        "disk.avail",
        "disk.total",
        "allocated.disk.indices",
        "jvm.heap.max",
        "fs.available",
        "fs.free",
        "fs.total",
        "transport.rx.bytes",
        "transport.tx.bytes",
        "breaker.fielddata.estimated",
        "breaker.request.estimated",
        "indices.store.size",
    ]:
        if byte_col in result.columns:
            result[f"{byte_col}.human"] = result[byte_col].apply(_bytes_fmt)

    return result.fillna("")


# -----------------------------
# Risk analysis and summaries
# -----------------------------

def build_alerts(data: Dict[str, Any], node_table: pd.DataFrame) -> List[Dict[str, str]]:
    health = data.get("health", {}) or {}
    indices = data.get("indices", pd.DataFrame())
    shards = data.get("shards", pd.DataFrame())
    thread_pool = data.get("thread_pool", pd.DataFrame())
    pending_tasks = data.get("pending_tasks", pd.DataFrame())
    recovery = data.get("recovery", pd.DataFrame())

    alerts: List[Dict[str, str]] = []
    status = _safe_str(health.get("status"), "unknown").lower()
    if status in {"yellow", "red"}:
        alerts.append(
            {
                "severity": "critical" if status == "red" else "warning",
                "area": "Cluster health",
                "detail": f"Cluster status is {status.upper()}.",
                "action": "Inspect red/yellow indices and unassigned shards first.",
            }
        )
    if health.get("timed_out") is True:
        alerts.append({"severity": "critical", "area": "Cluster health", "detail": "Cluster health request timed out.", "action": "Check master stability and pending cluster-state tasks."})

    unassigned = _to_int(health.get("unassigned_shards"))
    delayed = _to_int(health.get("delayed_unassigned_shards"))
    initializing = _to_int(health.get("initializing_shards"))
    relocating = _to_int(health.get("relocating_shards"))
    if unassigned:
        alerts.append({"severity": "critical", "area": "Shard allocation", "detail": f"{unassigned:,} unassigned shard(s).", "action": "Review _cat/shards, allocation filtering, disk watermarks, and node failures."})
    if delayed:
        alerts.append({"severity": "warning", "area": "Shard allocation", "detail": f"{delayed:,} delayed unassigned shard(s).", "action": "Check delayed allocation timeout and recently departed nodes."})
    if initializing or relocating:
        alerts.append({"severity": "info", "area": "Shard movement", "detail": f"{initializing:,} initializing and {relocating:,} relocating shard(s).", "action": "Monitor recovery progress and disk/network pressure."})

    pending_count = len(pending_tasks) if isinstance(pending_tasks, pd.DataFrame) else 0
    health_pending = _to_int(health.get("number_of_pending_tasks"))
    if pending_count or health_pending:
        alerts.append({"severity": "warning", "area": "Cluster state", "detail": f"Pending tasks reported: health={health_pending:,}, cat={pending_count:,}.", "action": "Look for long-running cluster-state updates and master pressure."})

    if not node_table.empty:
        for _, row in node_table.iterrows():
            name = _safe_str(row.get("name"))
            checks = [
                ("heap.percent", 85, "JVM heap"),
                ("ram.percent", 90, "RAM"),
                ("cpu", 85, "CPU"),
                ("disk.used_percent", 85, "Disk"),
                ("file_desc.percent", 80, "File descriptors"),
                ("thread_pool.queue.total", 0, "Thread-pool queue"),
                ("thread_pool.rejected.total", 0, "Thread-pool rejections"),
            ]
            for col, threshold, label in checks:
                if col not in node_table.columns:
                    continue
                value = _to_num(row.get(col))
                if (threshold == 0 and value > 0) or (threshold > 0 and value >= threshold):
                    sev = "critical" if label in {"Disk", "JVM heap", "Thread-pool rejections"} and value >= max(threshold, 1) else "warning"
                    unit = "%" if threshold > 0 else ""
                    alerts.append({"severity": sev, "area": f"Node {name}", "detail": f"{label} is {value:g}{unit}.", "action": "Inspect node load, hot threads, allocation, and workload spikes."})

    if not indices.empty and "health" in indices.columns:
        bad = indices[indices["health"].astype(str).str.lower().isin(["yellow", "red"])]
        if not bad.empty:
            counts = bad["health"].astype(str).str.lower().value_counts().to_dict()
            detail = ", ".join(f"{k}: {v}" for k, v in counts.items())
            alerts.append({"severity": "warning", "area": "Indices", "detail": f"Unhealthy indices detected ({detail}).", "action": "Open CAT Indices and CAT Shards for affected index names."})

    if not shards.empty and "state" in shards.columns:
        bad_states = shards[~shards["state"].astype(str).str.upper().isin(["STARTED"])]
        if not bad_states.empty:
            state_counts = bad_states["state"].astype(str).str.upper().value_counts().to_dict()
            detail = ", ".join(f"{k}: {v}" for k, v in state_counts.items())
            alerts.append({"severity": "warning", "area": "Shards", "detail": f"Non-started shards: {detail}.", "action": "Review recovery stage, unassigned reason, and disk allocation settings."})

    if not thread_pool.empty:
        tp = _coerce_columns(thread_pool, ["active", "queue", "rejected", "completed"])
        rejected = _to_int(tp["rejected"].sum()) if "rejected" in tp.columns else 0
        queued = _to_int(tp["queue"].sum()) if "queue" in tp.columns else 0
        if rejected or queued:
            alerts.append({"severity": "warning", "area": "Thread pools", "detail": f"Queued={queued:,}, rejected={rejected:,}.", "action": "Check search/write pressure and tune clients before thread pools saturate."})

    if not recovery.empty:
        active_recovery = recovery.copy()
        if "stage" in active_recovery.columns:
            active_recovery = active_recovery[~active_recovery["stage"].astype(str).str.lower().isin(["done", ""]) ]
        if not active_recovery.empty:
            alerts.append({"severity": "info", "area": "Recovery", "detail": f"{len(active_recovery):,} shard recovery row(s) currently visible.", "action": "Watch source/target hosts and bytes/files percentages."})

    return alerts


def risk_score(health: Dict[str, Any], alerts: List[Dict[str, str]]) -> Tuple[int, str]:
    score = STATUS_WEIGHT.get(_safe_str(health.get("status"), "unknown").lower(), 15)
    score += min(_to_int(health.get("unassigned_shards")) * 4, 20)
    score += min(_to_int(health.get("number_of_pending_tasks")) * 2, 10)
    for alert in alerts:
        if alert["severity"] == "critical":
            score += 8
        elif alert["severity"] == "warning":
            score += 4
        else:
            score += 1
    score = max(0, min(100, score))
    posture = "STABLE"
    if score >= 75:
        posture = "CRITICAL"
    elif score >= 45:
        posture = "DEGRADED"
    elif score >= 20:
        posture = "WATCH"
    return score, posture


# -----------------------------
# Default-style topology graph
# -----------------------------

def _node_severity(row: pd.Series) -> str:
    if _to_num(row.get("disk.used_percent")) >= 90 or _to_num(row.get("heap.percent")) >= 90:
        return "critical"
    if _to_num(row.get("disk.used_percent")) >= 80 or _to_num(row.get("heap.percent")) >= 80 or _to_num(row.get("cpu")) >= 80:
        return "warning"
    if _safe_str(row.get("master")) == "*":
        return "master"
    return "normal"


def _node_color(severity: str) -> Dict[str, str]:
    return {
        "critical": {"background": "#fee2e2", "border": "#dc2626", "highlight": {"background": "#fecaca", "border": "#b91c1c"}},
        "warning": {"background": "#fef3c7", "border": "#d97706", "highlight": {"background": "#fde68a", "border": "#b45309"}},
        "master": {"background": "#dbeafe", "border": "#2563eb", "highlight": {"background": "#bfdbfe", "border": "#1d4ed8"}},
        "normal": {"background": "#dcfce7", "border": "#16a34a", "highlight": {"background": "#bbf7d0", "border": "#15803d"}},
        "index_red": {"background": "#fee2e2", "border": "#dc2626"},
        "index_yellow": {"background": "#fef3c7", "border": "#d97706"},
        "index_green": {"background": "#dcfce7", "border": "#16a34a"},
        "cluster": {"background": "#e0f2fe", "border": "#0284c7", "highlight": {"background": "#bae6fd", "border": "#0369a1"}},
        "unassigned": {"background": "#fee2e2", "border": "#dc2626"},
    }.get(severity, {"background": "#f3f4f6", "border": "#6b7280"})


def _roles(role: str) -> str:
    role = _safe_str(role, "-")
    names = []
    if "m" in role:
        names.append("master-eligible")
    if "d" in role:
        names.append("data")
    if "i" in role:
        names.append("ingest")
    if role == "-":
        names.append("coordinating-only")
    return ", ".join(names) if names else role


def _tooltip(title: str, fields: List[Tuple[str, Any]]) -> str:
    rows = "".join(
        f"<tr><td style='padding:2px 10px 2px 0;color:#4b5563'>{escape(str(k))}</td><td style='padding:2px 0;color:#111827'>{escape(_safe_str(v))}</td></tr>"
        for k, v in fields
    )
    return f"<div style='font-family:system-ui, sans-serif;max-width:380px'><b style='color:#111827'>{escape(title)}</b><table>{rows}</table></div>"


def render_topology_graph(
    health: Dict[str, Any],
    node_table: pd.DataFrame,
    indices: pd.DataFrame,
    shards: pd.DataFrame,
    max_indices: int,
    include_index_nodes: bool,
    height: int,
) -> None:
    if Network is None:
        st.warning("Install `pyvis` to render the interactive topology graph: `pip install pyvis`.")
        return

    net = Network(height=f"{height}px", width="100%", bgcolor="#ffffff", font_color="#111827", directed=False)
    net.barnes_hut(gravity=-7200, central_gravity=0.18, spring_length=170, spring_strength=0.035, damping=0.21)

    cluster_name = _safe_str(health.get("cluster_name"), "cluster")
    status = _safe_str(health.get("status"), "unknown").lower()
    cluster_title = _tooltip(
        f"Cluster: {cluster_name}",
        [
            ("Status", _status_label(status)),
            ("Nodes", health.get("number_of_nodes", "-")),
            ("Data nodes", health.get("number_of_data_nodes", "-")),
            ("Active shards", health.get("active_shards", "-")),
            ("Primary shards", health.get("active_primary_shards", "-")),
            ("Unassigned shards", health.get("unassigned_shards", "-")),
            ("Relocating", health.get("relocating_shards", "-")),
            ("Initializing", health.get("initializing_shards", "-")),
            ("Active shard %", health.get("active_shards_percent_as_number", "-")),
        ],
    )
    net.add_node(
        "cluster",
        label=f"{cluster_name}\n{_status_label(status)}",
        title=cluster_title,
        shape="hexagon",
        size=42,
        color=_node_color("cluster") if status not in {"red", "yellow"} else _node_color("critical" if status == "red" else "warning"),
        borderWidth=3,
    )

    if not node_table.empty:
        for _, row in node_table.iterrows():
            name = _safe_str(row.get("name"))
            node_id = f"node::{name}"
            severity = _node_severity(row)
            label = f"{name}\n{_safe_str(row.get('node.role'))} | heap {_to_num(row.get('heap.percent')):g}% | disk {_to_num(row.get('disk.used_percent')):g}%"
            title = _tooltip(
                f"Node: {name}",
                [
                    ("IP", row.get("ip", "-")),
                    ("Host", row.get("host", "-")),
                    ("Roles", _roles(row.get("node.role", "-"))),
                    ("Elected master", "yes" if _safe_str(row.get("master")) == "*" else "no"),
                    ("Version", row.get("version", "-")),
                    ("Uptime", row.get("uptime", "-")),
                    ("Heap", f"{_to_num(row.get('heap.percent')):g}%"),
                    ("RAM", f"{_to_num(row.get('ram.percent')):g}%"),
                    ("CPU", f"{_to_num(row.get('cpu')):g}%"),
                    ("Load", f"{row.get('load_1m','-')} / {row.get('load_5m','-')} / {row.get('load_15m','-')}"),
                    ("Disk used", f"{_to_num(row.get('disk.used_percent')):g}%"),
                    ("Disk avail", row.get("disk.avail.human", row.get("disk.avail", "-"))),
                    ("Allocated shards", row.get("total_shards", row.get("allocated.shards", "-"))),
                    ("Primary / Replica", f"{row.get('primary_shards','-')} / {row.get('replica_shards','-')}"),
                    ("Docs", row.get("indices.docs.count", "-")),
                    ("Store", row.get("indices.store.size.human", "-")),
                    ("Thread queue", row.get("thread_pool.queue.total", "-")),
                    ("Thread rejected", row.get("thread_pool.rejected.total", "-")),
                ],
            )
            shard_count = _to_num(row.get("total_shards", row.get("allocated.shards", 1)))
            size = max(18, min(48, 18 + shard_count * 0.9))
            net.add_node(node_id, label=label, title=title, shape="dot", size=size, color=_node_color(severity), borderWidth=3)
            net.add_edge("cluster", node_id, color="#94a3b8", width=1.5, title="cluster membership")

    if include_index_nodes and not indices.empty and not shards.empty:
        idx = indices.copy()
        idx = _coerce_columns(idx, ["store.size", "docs.count", "docs.deleted"])
        troubled = idx[idx.get("health", "").astype(str).str.lower().isin(["red", "yellow"])] if "health" in idx.columns else pd.DataFrame()
        largest = idx.sort_values("store.size", ascending=False).head(max_indices)
        selected = pd.concat([troubled, largest]).drop_duplicates(subset=["index"]).head(max_indices)

        shard_map: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
        unassigned_by_index: Counter = Counter()
        for _, shard in shards.iterrows():
            index_name = _safe_str(shard.get("index"))
            node_name = _safe_str(shard.get("node"), "")
            state = _safe_str(shard.get("state"), "unknown").upper()
            role = _safe_str(shard.get("prirep"), "?")
            if node_name and node_name != "-":
                shard_map[(node_name, index_name)][f"{role}:{state}"] += 1
            else:
                unassigned_by_index[index_name] += 1

        if unassigned_by_index:
            net.add_node(
                "unassigned",
                label=f"UNASSIGNED\n{sum(unassigned_by_index.values())} shard(s)",
                title=_tooltip("Unassigned shards", [(idx_name, count) for idx_name, count in unassigned_by_index.most_common(25)]),
                shape="triangle",
                size=34,
                color=_node_color("unassigned"),
                borderWidth=3,
            )
            net.add_edge("cluster", "unassigned", color="#dc2626", width=2.0)

        for _, row in selected.iterrows():
            index_name = _safe_str(row.get("index"))
            h = _safe_str(row.get("health"), "unknown").lower()
            color_key = "index_green" if h == "green" else "index_yellow" if h == "yellow" else "index_red" if h == "red" else "normal"
            index_id = f"index::{index_name}"
            title = _tooltip(
                f"Index: {index_name}",
                [
                    ("Health", _status_label(h)),
                    ("Status", row.get("status", "-")),
                    ("Primaries", row.get("pri", "-")),
                    ("Replicas", row.get("rep", "-")),
                    ("Docs", f"{_to_int(row.get('docs.count')):,}"),
                    ("Deleted docs", f"{_to_int(row.get('docs.deleted')):,}"),
                    ("Store", _bytes_fmt(row.get("store.size"))),
                    ("Primary store", _bytes_fmt(row.get("pri.store.size"))),
                    ("Unassigned shards", unassigned_by_index.get(index_name, 0)),
                ],
            )
            net.add_node(
                index_id,
                label=f"{index_name}\n{_status_label(h)}",
                title=title,
                shape="box",
                size=18,
                color=_node_color(color_key),
                borderWidth=2,
            )
            if unassigned_by_index.get(index_name, 0):
                net.add_edge("unassigned", index_id, color="#dc2626", width=1.6, title=f"{unassigned_by_index[index_name]} unassigned shard(s)")
            for (node_name, idx_name), counts in shard_map.items():
                if idx_name != index_name:
                    continue
                total = sum(counts.values())
                net.add_edge(
                    f"node::{node_name}",
                    index_id,
                    color="#16a34a" if h == "green" else "#d97706" if h == "yellow" else "#dc2626",
                    width=max(0.6, min(4, total * 0.55)),
                    title=", ".join(f"{k}={v}" for k, v in counts.items()),
                )

    net.set_options(
        """
        var options = {
          "nodes": {
            "font": {"face": "system-ui", "size": 13, "color": "#111827"}
          },
          "edges": {
            "smooth": {"type": "dynamic"},
            "color": {"inherit": false}
          },
          "interaction": {"hover": true, "tooltipDelay": 120, "navigationButtons": true, "keyboard": true},
          "physics": {
            "enabled": true,
            "stabilization": {"enabled": true, "iterations": 160}
          }
        }
        """
    )
    html = net.generate_html(notebook=False)
    components.html(html, height=height + 40, scrolling=True)


# -----------------------------
# Streamlit render functions
# -----------------------------

def render_alerts(alerts: List[Dict[str, str]]) -> None:
    st.subheader("Signal analysis")
    if not alerts:
        st.success("No major risk signals detected by this dashboard.")
        return

    for alert in alerts[:20]:
        sev = alert.get("severity", "info")
        message = f"**{alert.get('area', 'Signal')}** — {alert.get('detail', '')}  \nAction: {alert.get('action', '-')}"
        if sev == "critical":
            st.error(message)
        elif sev == "warning":
            st.warning(message)
        else:
            st.info(message)
    if len(alerts) > 20:
        st.caption(f"Showing first 20 of {len(alerts):,} detected signals.")


def render_health_metrics(health: Dict[str, Any], score: int, posture: str) -> None:
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Cluster status", _status_label(health.get("status")))
    c2.metric("Posture", posture)
    c3.metric("Risk score", f"{score}/100")
    c4.metric("Nodes", f"{_to_int(health.get('number_of_nodes')):,}")
    c5.metric("Data nodes", f"{_to_int(health.get('number_of_data_nodes')):,}")
    active_pct = _to_num(health.get("active_shards_percent_as_number"))
    c6.metric("Active shards", f"{active_pct:.2f}%")

    c7, c8, c9, c10, c11, c12 = st.columns(6)
    c7.metric("Primary shards", f"{_to_int(health.get('active_primary_shards')):,}")
    c8.metric("Total active shards", f"{_to_int(health.get('active_shards')):,}")
    c9.metric("Unassigned", f"{_to_int(health.get('unassigned_shards')):,}")
    c10.metric("Initializing", f"{_to_int(health.get('initializing_shards')):,}")
    c11.metric("Relocating", f"{_to_int(health.get('relocating_shards')):,}")
    c12.metric("Pending tasks", f"{_to_int(health.get('number_of_pending_tasks')):,}")


def render_distribution_charts(node_table: pd.DataFrame, indices: pd.DataFrame, shards: pd.DataFrame) -> None:
    left, right = st.columns(2)
    with left:
        st.subheader("Node pressure radar")
        if node_table.empty:
            st.info("No node rows returned.")
        else:
            chart_cols = [c for c in ["heap.percent", "ram.percent", "cpu", "disk.used_percent"] if c in node_table.columns]
            if chart_cols:
                chart_data = node_table.set_index("name")[chart_cols]
                st.bar_chart(chart_data)
            else:
                st.info("Node pressure columns are unavailable from CAT nodes.")

    with right:
        st.subheader("Shard state distribution")
        if shards.empty or "state" not in shards.columns:
            st.info("No shard state rows returned.")
        else:
            state_counts = shards["state"].astype(str).str.upper().value_counts().reset_index()
            state_counts.columns = ["state", "count"]
            st.bar_chart(state_counts.set_index("state"))

    left2, right2 = st.columns(2)
    with left2:
        st.subheader("Index health")
        if indices.empty or "health" not in indices.columns:
            st.info("No index health rows returned.")
        else:
            idx_health = indices["health"].astype(str).str.upper().value_counts().reset_index()
            idx_health.columns = ["health", "count"]
            st.bar_chart(idx_health.set_index("health"))
    with right2:
        st.subheader("Top indices by store size")
        if indices.empty or "store.size" not in indices.columns:
            st.info("No index storage rows returned.")
        else:
            idx = _coerce_columns(indices, ["store.size"]).sort_values("store.size", ascending=False).head(15)
            st.bar_chart(idx.set_index("index")["store.size"])


def render_detail_tabs(data: Dict[str, Any], node_table: pd.DataFrame, alerts: List[Dict[str, str]]) -> None:
    tabs = st.tabs([
        "Nodes",
        "Indices",
        "Shards",
        "Thread pools",
        "Recovery",
        "Pending tasks",
        "Master",
        "Raw health",
    ])

    with tabs[0]:
        st.subheader("Enriched node inventory")
        st.dataframe(node_table, use_container_width=True, hide_index=True)
        if not node_table.empty:
            st.download_button("Download nodes CSV", node_table.to_csv(index=False).encode("utf-8"), "cluster_monitor_nodes.csv", "text/csv")

    with tabs[1]:
        indices = data.get("indices", pd.DataFrame())
        st.subheader("Index health and storage")
        st.dataframe(indices, use_container_width=True, hide_index=True)
        if isinstance(indices, pd.DataFrame) and not indices.empty:
            st.download_button("Download indices CSV", indices.to_csv(index=False).encode("utf-8"), "cluster_monitor_indices.csv", "text/csv")

    with tabs[2]:
        shards = data.get("shards", pd.DataFrame())
        st.subheader("Shard placement")
        show_problem_only = st.checkbox("Show only non-started or unassigned shards", value=True)
        display = shards
        if show_problem_only and isinstance(shards, pd.DataFrame) and not shards.empty and "state" in shards.columns:
            display = shards[~shards["state"].astype(str).str.upper().isin(["STARTED"])]
        st.dataframe(display, use_container_width=True, hide_index=True)

    with tabs[3]:
        thread_pool = data.get("thread_pool", pd.DataFrame())
        st.subheader("Thread-pool activity")
        if isinstance(thread_pool, pd.DataFrame) and not thread_pool.empty:
            tp = _coerce_columns(thread_pool, ["active", "queue", "rejected", "completed"])
            st.dataframe(tp, use_container_width=True, hide_index=True)
            pressure = tp[(tp.get("queue", 0) > 0) | (tp.get("rejected", 0) > 0)] if "queue" in tp.columns and "rejected" in tp.columns else pd.DataFrame()
            if not pressure.empty:
                st.warning("Thread-pool queues or rejections detected.")
                st.dataframe(pressure, use_container_width=True, hide_index=True)
        else:
            st.info("No thread-pool rows returned or this CAT endpoint was unavailable.")

    with tabs[4]:
        recovery = data.get("recovery", pd.DataFrame())
        st.subheader("Shard recovery")
        st.dataframe(recovery, use_container_width=True, hide_index=True)

    with tabs[5]:
        pending = data.get("pending_tasks", pd.DataFrame())
        tasks = data.get("tasks", pd.DataFrame())
        st.subheader("Pending cluster-state tasks")
        st.dataframe(pending, use_container_width=True, hide_index=True)
        st.subheader("Running tasks")
        st.dataframe(tasks, use_container_width=True, hide_index=True)

    with tabs[6]:
        master = data.get("master", pd.DataFrame())
        st.subheader("Elected master")
        st.dataframe(master, use_container_width=True, hide_index=True)

    with tabs[7]:
        st.subheader("Raw _cluster/health response")
        st.json(data.get("health", {}))
        optional_errors = data.get("optional_errors", {}) or {}
        nodes_stats_error = data.get("nodes_stats_error", "")
        if optional_errors or nodes_stats_error:
            st.subheader("Collection warnings")
            if nodes_stats_error:
                st.warning(f"_nodes/stats was unavailable: {nodes_stats_error}")
            for key, value in optional_errors.items():
                st.warning(f"{key} was unavailable: {value}")


def render(config: ESConfig) -> None:
    st.header("Cluster Health Monitor")
    st.caption("Broad Elasticsearch 6.8.x health dashboard combining _cluster/health, CAT APIs, and optional _nodes/stats.")

    result_key = "cluster_monitor_last_result"

    with st.expander("Monitor options", expanded=True):
        col1, col2, col3 = st.columns(3)
        deep_stats = col1.checkbox("Collect deep _nodes/stats", value=True, help="Adds JVM, filesystem, transport, breaker, and thread-pool totals. It can be heavier on large clusters.")
        include_index_nodes = col2.checkbox("Show index nodes in topology", value=True, help="Adds top/troubled indices to the topology graph.")
        max_indices = col3.slider("Max index nodes in graph", min_value=5, max_value=50, value=18, step=1)
        graph_height = st.slider("Topology graph height", min_value=450, max_value=1200, value=720, step=30)

    run = st.button("Run cluster monitor", type="primary")
    if run:
        try:
            with st.spinner("Collecting cluster telemetry..."):
                data = fetch_monitor_data(config, deep_stats=deep_stats)
                node_table = enrich_node_table(data["nodes"], data["allocation"], data["shards"], data.get("nodes_stats", {}))
                alerts = build_alerts(data, node_table)
                score, posture = risk_score(data.get("health", {}), alerts)
                st.session_state[result_key] = {
                    "data": data,
                    "node_table": node_table,
                    "alerts": alerts,
                    "score": score,
                    "posture": posture,
                }
        except Exception as error:
            render_http_error(error)

    if result_key not in st.session_state:
        st.info("Click **Run cluster monitor** to collect the combined health view. Results are kept temporarily in this session until you run again.")
        st.markdown(
            """
            This page combines:
            - `GET /_cluster/health?level=indices`
            - `GET /_cat/nodes`
            - `GET /_cat/allocation`
            - `GET /_cat/indices`
            - `GET /_cat/shards`
            - `GET /_cat/master`
            - best-effort `GET /_cat/pending_tasks`, `/_cat/tasks`, `/_cat/thread_pool`, and `/_cat/recovery`
            - optional `GET /_nodes/stats/os,process,jvm,fs,thread_pool,transport,http,indices,breaker`
            """
        )
        return

    saved = st.session_state[result_key]
    data = saved["data"]
    node_table = saved["node_table"]
    alerts = saved["alerts"]
    score = saved["score"]
    posture = saved["posture"]

    st.caption("Showing the last temporary cluster result saved in this session. Click **Run cluster monitor** to update it.")
    render_health_metrics(data.get("health", {}), score, posture)
    st.divider()

    left, right = st.columns([2, 1])
    with left:
        st.subheader("Interactive topology graph")
        render_topology_graph(data.get("health", {}), node_table, data.get("indices", pd.DataFrame()), data.get("shards", pd.DataFrame()), max_indices, include_index_nodes, graph_height)
    with right:
        render_alerts(alerts)

    st.divider()
    render_distribution_charts(node_table, data.get("indices", pd.DataFrame()), data.get("shards", pd.DataFrame()))
    st.divider()
    render_detail_tabs(data, node_table, alerts)
