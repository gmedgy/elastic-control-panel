from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from dev_tools import render_editable_dev_tools
from es_client import ESConfig, cat_request, es_raw_request, filter_dataframe, flatten_dict, quote_path_value, render_http_error


DEFAULT_QUERY = {
    "query": {"match_all": {}},
    "sort": ["_doc"],
    "size": 25,
}

META_COLUMNS = ["_index", "_type", "_id", "_score"]


def _hits_total(search_json: Dict[str, Any]) -> int:
    total = (search_json.get("hits") or {}).get("total", 0)
    if isinstance(total, dict):
        return int(total.get("value", 0))
    try:
        return int(total)
    except Exception:
        return 0


def _parse_field_list(raw: str) -> List[str]:
    fields: List[str] = []
    for part in (raw or "").replace("\n", ",").split(","):
        field = part.strip()
        if field and field not in fields:
            fields.append(field)
    return fields


def _iso_from_date_time(date_value, time_value, append_z: bool) -> str:
    dt = datetime.combine(date_value, time_value)
    text = dt.isoformat(timespec="seconds")
    return f"{text}Z" if append_z else text


def _ensure_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def apply_timestamp_filter(
    body: Dict[str, Any],
    field_name: str,
    start_value: str,
    end_value: str,
    sort_desc: bool,
) -> Dict[str, Any]:
    """Add an @timestamp-style range filter while preserving the user's query."""
    body = dict(body or {})
    field_name = (field_name or "@timestamp").strip() or "@timestamp"
    range_filter = {"range": {field_name: {"gte": start_value, "lte": end_value}}}

    existing_query = body.get("query") or {"match_all": {}}
    if isinstance(existing_query, dict) and "bool" in existing_query and isinstance(existing_query["bool"], dict):
        bool_query = dict(existing_query["bool"])
        existing_filter = _ensure_list(bool_query.get("filter"))
        existing_filter.append(range_filter)
        bool_query["filter"] = existing_filter
        body["query"] = {"bool": bool_query}
    else:
        body["query"] = {
            "bool": {
                "must": [existing_query],
                "filter": [range_filter],
            }
        }

    if sort_desc:
        body["sort"] = [{field_name: {"order": "desc"}}, "_doc"]

    return body


def apply_source_fields(body: Dict[str, Any], fields: List[str], restrict_source: bool) -> Dict[str, Any]:
    body = dict(body or {})
    if fields and restrict_source:
        body["_source"] = fields
    return body


def hits_to_table(search_json: Dict[str, Any]) -> pd.DataFrame:
    hits = ((search_json or {}).get("hits") or {}).get("hits") or []
    rows: List[Dict[str, Any]] = []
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
        if "fields" in hit and isinstance(hit["fields"], dict):
            for key, value in flatten_dict(hit["fields"]).items():
                row[f"fields.{key}"] = value
        rows.append(row)
    return pd.DataFrame(rows)


def load_indices(config: ESConfig) -> pd.DataFrame:
    return cat_request(config, "/_cat/indices", {"h": "health,status,index,docs.count,store.size", "bytes": "b", "s": "index"})


def render_record_detail(search_json: Dict[str, Any], selected_id: str) -> None:
    hits = ((search_json or {}).get("hits") or {}).get("hits") or []
    for hit in hits:
        if str(hit.get("_id")) == selected_id:
            st.subheader(f"Record detail: {selected_id}")
            st.json(hit)
            return
    st.info("Selected record was not found in the current result set.")


def render(config: ESConfig) -> None:
    st.header("Index Records Viewer")
    st.caption("View records stored in Elasticsearch indices using the Search API (`/{index}/_search`).")

    indices_key = "records_viewer_indices"
    result_key = "records_viewer_last_result"

    with st.expander("Index browser", expanded=False):
        col1, col2 = st.columns([1, 3])
        if col1.button("Load indices", key="records_load_indices"):
            try:
                st.session_state[indices_key] = load_indices(config)
            except Exception as error:
                render_http_error(error)
        if indices_key in st.session_state:
            idx_df = st.session_state[indices_key]
            if isinstance(idx_df, pd.DataFrame) and not idx_df.empty:
                search_idx = col2.text_input("Search loaded indices", key="records_index_search")
                st.dataframe(filter_dataframe(idx_df, search_idx), use_container_width=True, hide_index=True)
            else:
                st.info("No indices returned.")
        else:
            col2.info("Click **Load indices** to list index names before searching records.")

    now = datetime.utcnow().replace(microsecond=0)
    default_start = now - timedelta(days=1)

    with st.expander("Search request", expanded=True):
        index_pattern = st.text_input("Index or index pattern", value="_all", placeholder="Example: logstash-* or my-index", key="records_index_pattern")
        col1, col2, col3 = st.columns(3)
        from_value = col1.number_input("from", min_value=0, value=0, step=1, key="records_from")
        size_value = col2.number_input("size", min_value=1, max_value=1000, value=25, step=1, key="records_size")
        override_size = col3.checkbox("Override body from/size", value=True, key="records_override_size")

        st.markdown("**Timestamp filter**")
        use_timestamp_filter = st.checkbox("Filter by timestamp", value=False, key="records_use_timestamp_filter")
        ts_col1, ts_col2, ts_col3 = st.columns([1.2, 1, 1])
        timestamp_field = ts_col1.text_input("Timestamp field", value="@timestamp", key="records_timestamp_field")
        append_z = ts_col2.checkbox("Use UTC `Z` suffix", value=True, key="records_timestamp_append_z")
        sort_by_timestamp = ts_col3.checkbox("Sort newest first", value=True, key="records_sort_by_timestamp")

        t1, t2, t3, t4 = st.columns(4)
        start_date = t1.date_input("Start date", value=default_start.date(), key="records_start_date", disabled=not use_timestamp_filter)
        start_time = t2.time_input("Start time", value=default_start.time().replace(microsecond=0), step=60, key="records_start_time", disabled=not use_timestamp_filter)
        end_date = t3.date_input("End date", value=now.date(), key="records_end_date", disabled=not use_timestamp_filter)
        end_time = t4.time_input("End time", value=now.time().replace(microsecond=0), step=60, key="records_end_time", disabled=not use_timestamp_filter)

        st.markdown("**Fields to retrieve/show**")
        fields_text = st.text_area(
            "Source fields",
            value="",
            height=90,
            key="records_source_fields",
            help="Comma-separated or one field per line. Example: @timestamp, source.ip, destination.ip, event.action. Leave empty to retrieve all _source fields.",
        )
        restrict_source = st.checkbox(
            "Apply field list as `_source` filter in the request",
            value=True,
            key="records_restrict_source",
            help="When enabled, Elasticsearch returns only the fields listed above. When disabled, all fields are retrieved and the table display can still be filtered after the search.",
        )

        query_body = st.text_area(
            "Search body JSON",
            value=json.dumps(DEFAULT_QUERY, indent=2),
            height=260,
            key="records_query_body",
            help="Write any Elasticsearch 6.8 search body here: match_all, bool query, range filters, sort, _source, fields, etc. The controls above are applied when you click Run search.",
        )

        with st.expander("Preview effective body", expanded=False):
            try:
                preview_body = json.loads(query_body) if query_body.strip() else {}
                if override_size:
                    preview_body["from"] = int(from_value)
                    preview_body["size"] = int(size_value)
                selected_source_fields = _parse_field_list(fields_text)
                preview_body = apply_source_fields(preview_body, selected_source_fields, restrict_source)
                if use_timestamp_filter:
                    start_value = _iso_from_date_time(start_date, start_time, append_z)
                    end_value = _iso_from_date_time(end_date, end_time, append_z)
                    preview_body = apply_timestamp_filter(preview_body, timestamp_field, start_value, end_value, sort_by_timestamp)
                st.json(preview_body)
            except Exception as error:
                st.warning("Effective body preview is not available because the JSON body or controls are invalid.")
                st.code(str(error))

    run = st.button("Run search", type="primary", key="records_run_search")
    if run:
        try:
            body = json.loads(query_body) if query_body.strip() else {}
            if override_size:
                body["from"] = int(from_value)
                body["size"] = int(size_value)

            selected_source_fields = _parse_field_list(fields_text)
            body = apply_source_fields(body, selected_source_fields, restrict_source)

            if use_timestamp_filter:
                start_dt = datetime.combine(start_date, start_time)
                end_dt = datetime.combine(end_date, end_time)
                if end_dt < start_dt:
                    st.error("End timestamp must be greater than or equal to start timestamp.")
                    st.stop()
                start_value = _iso_from_date_time(start_date, start_time, append_z)
                end_value = _iso_from_date_time(end_date, end_time, append_z)
                body = apply_timestamp_filter(body, timestamp_field, start_value, end_value, sort_by_timestamp)

            safe_pattern = quote_path_value(index_pattern.strip() or "_all")
            result = es_raw_request(config, "POST", f"/{safe_pattern}/_search", {}, json.dumps(body))
            st.session_state[result_key] = {
                "result": result,
                "body": body,
                "path": f"/{safe_pattern}/_search",
                "selected_source_fields": selected_source_fields,
                "timestamp_filter_enabled": use_timestamp_filter,
            }
        except json.JSONDecodeError as error:
            st.error("Search body is not valid JSON.")
            st.code(str(error))
        except Exception as error:
            render_http_error(error)

    if result_key not in st.session_state:
        st.info("Click **Run search** to fetch records. Results are kept temporarily in this session until you run again.")
    else:
        payload = st.session_state[result_key]
        result = payload.get("result", {})
        search_json = result.get("json") or {}
        table = hits_to_table(search_json)
        status = result.get("status_code")
        if result.get("ok"):
            st.success(f"Search completed with HTTP {status} in {result.get('elapsed_ms')} ms")
        else:
            st.error(f"Search returned HTTP {status}")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Returned hits", f"{len(table):,}")
        c2.metric("Total hits", f"{_hits_total(search_json):,}")
        c3.metric("Took", f"{search_json.get('took', '-')} ms")
        c4.metric("Timed out", str(search_json.get("timed_out", "-")))

        tabs = st.tabs(["Records table", "Record detail", "Raw JSON", "Request body"])
        with tabs[0]:
            if table.empty:
                st.warning("No records returned or response could not be converted to a table.")
            else:
                available_columns = table.columns.tolist()
                selected_fields = payload.get("selected_source_fields") or []
                preferred_columns = [c for c in META_COLUMNS if c in available_columns]
                preferred_columns.extend([c for c in selected_fields if c in available_columns and c not in preferred_columns])
                if not preferred_columns:
                    preferred_columns = available_columns

                display_key = "records_display_columns"
                if display_key in st.session_state:
                    st.session_state[display_key] = [
                        column for column in st.session_state[display_key] if column in available_columns
                    ] or preferred_columns

                display_columns = st.multiselect(
                    "Columns to show",
                    options=available_columns,
                    default=preferred_columns,
                    key=display_key,
                    help="Choose which returned fields appear in the table. This does not re-run the search.",
                )
                if not display_columns:
                    st.warning("Select at least one column to display.")
                else:
                    search = st.text_input("Search records table", key="records_table_search")
                    filtered = filter_dataframe(table[display_columns], search)
                    st.dataframe(filtered, use_container_width=True, hide_index=True)
                    st.download_button("Download records CSV", filtered.to_csv(index=False).encode("utf-8"), "records_viewer.csv", "text/csv")
        with tabs[1]:
            if table.empty or "_id" not in table.columns:
                st.info("No record IDs available.")
            else:
                selected_id = st.selectbox("Select record ID", table["_id"].astype(str).tolist(), key="records_selected_id")
                render_record_detail(search_json, selected_id)
        with tabs[2]:
            st.json(search_json if search_json else result)
        with tabs[3]:
            st.json(payload.get("body", {}))

    try:
        current_body = json.loads(st.session_state.get("records_query_body", json.dumps(DEFAULT_QUERY)))
        if st.session_state.get("records_override_size", True):
            current_body["from"] = int(st.session_state.get("records_from", 0))
            current_body["size"] = int(st.session_state.get("records_size", 25))
        current_fields = _parse_field_list(st.session_state.get("records_source_fields", ""))
        current_body = apply_source_fields(current_body, current_fields, st.session_state.get("records_restrict_source", True))
        if st.session_state.get("records_use_timestamp_filter", False):
            start_value = _iso_from_date_time(
                st.session_state.get("records_start_date"),
                st.session_state.get("records_start_time", time(0, 0)),
                st.session_state.get("records_timestamp_append_z", True),
            )
            end_value = _iso_from_date_time(
                st.session_state.get("records_end_date"),
                st.session_state.get("records_end_time", time(23, 59)),
                st.session_state.get("records_timestamp_append_z", True),
            )
            current_body = apply_timestamp_filter(
                current_body,
                st.session_state.get("records_timestamp_field", "@timestamp"),
                start_value,
                end_value,
                st.session_state.get("records_sort_by_timestamp", True),
            )
        default_body = json.dumps(current_body, indent=2)
    except Exception:
        default_body = st.session_state.get("records_query_body", json.dumps(DEFAULT_QUERY, indent=2))
    safe_pattern = quote_path_value((st.session_state.get("records_index_pattern") or "_all").strip())
    render_editable_dev_tools(
        config=config,
        key_prefix="records_viewer",
        default_method="POST",
        default_path=f"/{safe_pattern}/_search",
        default_params={},
        default_body=default_body,
    )
