from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

from dev_tools import render_editable_dev_tools
from docs_catalog import get_doc_info
from es_client import (
    ESConfig,
    cat_request,
    cat_text_request,
    coerce_numeric_columns,
    filter_dataframe,
    parse_extra_params,
    quote_path_value,
    render_download,
    render_http_error,
)


@dataclass(frozen=True)
class CatApiSpec:
    title: str
    endpoint: str
    description: str
    file_stem: str
    path_param_label: Optional[str] = None
    path_param_placeholder: str = ""
    path_param_default: str = ""
    path_param_required: bool = False
    default_params: Dict[str, str] = field(default_factory=dict)
    help_path: Optional[str] = None
    notes: List[str] = field(default_factory=list)


def build_path(spec: CatApiSpec, path_value: str) -> str:
    path = spec.endpoint.strip("/")
    if spec.path_param_label:
        path_value = (path_value or "").strip()
        if path_value:
            path = f"{path}/{quote_path_value(path_value)}"
    return path


def render_official_docs(spec: CatApiSpec) -> None:
    doc = get_doc_info(spec.file_stem)
    if not doc:
        return

    st.divider()
    st.subheader("Official documentation")
    if doc.url:
        st.markdown(f"Source: [{doc.source_label}]({doc.url})")
    else:
        st.markdown(f"Source: {doc.source_label}")

    st.info(
        "This is a concise in-app documentation summary with examples and links. "
        "Open the official Elastic page for the complete original documentation."
    )

    if doc.summary:
        st.markdown("**Summary**")
        for item in doc.summary:
            st.markdown(f"- {item}")

    if doc.useful_for:
        st.markdown("**Useful for**")
        for item in doc.useful_for:
            st.markdown(f"- {item}")

    if doc.examples:
        st.markdown("**Examples**")
        st.code("\n".join(doc.examples), language="http")

    if doc.important_notes:
        st.markdown("**Important notes**")
        for item in doc.important_notes:
            st.markdown(f"- {item}")


def _build_params(spec: CatApiSpec, h_value: str, s_value: str, bytes_unit: str, time_unit: str, size_unit: str, extra_params_raw: str) -> Dict[str, str]:
    params: Dict[str, str] = {}
    # Start with defaults except h/s/bytes/time/size; these are controlled by widgets.
    for key, value in spec.default_params.items():
        if key not in {"h", "s", "bytes", "time", "size"}:
            params[key] = value
    if h_value.strip():
        params["h"] = h_value.strip()
    if s_value.strip():
        params["s"] = s_value.strip()
    if bytes_unit != "default":
        params["bytes"] = bytes_unit
    if time_unit != "default":
        params["time"] = time_unit
    if size_unit not in {"default", ""}:
        params["size"] = size_unit
    params.update(parse_extra_params(extra_params_raw))
    return params


def _render_cat_results(spec: CatApiSpec, result: Dict[str, object]) -> None:
    df_raw = result.get("df")
    if not isinstance(df_raw, pd.DataFrame) or df_raw.empty:
        st.warning("No rows returned.")
        return

    df = coerce_numeric_columns(df_raw)
    path = result.get("path", "")

    c1, c2, c3 = st.columns(3)
    c1.metric("Rows", f"{len(df):,}")
    c2.metric("Columns", f"{len(df.columns):,}")
    c3.metric("Endpoint", f"/{path}")

    if "health" in df.columns:
        st.subheader("Health Summary")
        health_df = df["health"].astype(str).value_counts().reset_index()
        health_df.columns = ["health", "count"]
        st.bar_chart(health_df.set_index("health"))

    numeric_cols = [col for col in df.columns if pd.api.types.is_numeric_dtype(df[col])]
    text_cols = [col for col in df.columns if col not in numeric_cols]

    if numeric_cols:
        st.subheader("Quick Chart")
        chart_col1, chart_col2, chart_col3 = st.columns([2, 2, 1])
        y_col = chart_col1.selectbox("Numeric column", numeric_cols, key=f"{spec.file_stem}_chart_y")
        label_options = text_cols or list(df.columns)
        default_label = next((c for c in ["index", "node", "name", "id", "ip", "host", "repository", "alias"] if c in label_options), label_options[0])
        label_col = chart_col2.selectbox(
            "Label column",
            label_options,
            index=label_options.index(default_label),
            key=f"{spec.file_stem}_chart_label",
        )
        top_n = chart_col3.number_input("Top N", min_value=5, max_value=100, value=20, key=f"{spec.file_stem}_top_n")
        chart_df = df.sort_values(y_col, ascending=False).head(int(top_n))
        st.bar_chart(chart_df.set_index(label_col)[y_col])

    st.subheader("Data Table")
    search = st.text_input("Search table", key=f"{spec.file_stem}_search")
    table = filter_dataframe(df, search)
    st.dataframe(table, use_container_width=True, hide_index=True)
    render_download(table, f"{spec.file_stem}.csv")


def render_cat_page(config: ESConfig, spec: CatApiSpec) -> None:
    st.header(spec.title)
    st.caption(f"Endpoint: `GET /{spec.endpoint}`")
    st.write(spec.description)

    result_key = f"{spec.file_stem}_last_result"
    help_key = f"{spec.file_stem}_help_text"

    if spec.notes:
        with st.expander("Notes", expanded=False):
            for note in spec.notes:
                st.markdown(f"- {note}")

    with st.expander("Request options", expanded=True):
        path_value = spec.path_param_default
        if spec.path_param_label:
            path_value = st.text_input(
                spec.path_param_label,
                value=spec.path_param_default,
                placeholder=spec.path_param_placeholder,
                key=f"{spec.file_stem}_path_value",
            )

        col1, col2 = st.columns(2)
        h_value = col1.text_input(
            "Columns (`h`)",
            value=spec.default_params.get("h", ""),
            placeholder="Example: ip,name,heap.percent",
            key=f"{spec.file_stem}_h",
        )
        s_value = col2.text_input(
            "Sort (`s`)",
            value=spec.default_params.get("s", ""),
            placeholder="Example: store.size:desc",
            key=f"{spec.file_stem}_s",
        )

        col3, col4, col5 = st.columns(3)
        bytes_unit = col3.selectbox(
            "Bytes unit",
            ["default", "b", "kb", "mb", "gb"],
            index=["default", "b", "kb", "mb", "gb"].index(spec.default_params.get("bytes", "default"))
            if spec.default_params.get("bytes", "default") in ["default", "b", "kb", "mb", "gb"]
            else 0,
            key=f"{spec.file_stem}_bytes",
        )
        time_options = ["default", "ms", "s", "m", "h"]
        default_time = spec.default_params.get("time", "default")
        time_unit = col4.selectbox(
            "Time unit",
            time_options,
            index=time_options.index(default_time) if default_time in time_options else 0,
            key=f"{spec.file_stem}_time",
        )
        size_options = ["default", "k", "m", "g", "t"]
        default_size = spec.default_params.get("size", "default")
        size_unit = col5.selectbox(
            "Size unit",
            size_options,
            index=size_options.index(default_size) if default_size in size_options else 0,
            key=f"{spec.file_stem}_size",
        )

        extra_params_raw = st.text_area(
            "Extra query parameters",
            value="",
            placeholder="Example:\nlocal=true\nmaster_timeout=30s",
            height=90,
            key=f"{spec.file_stem}_extra",
        )

    params = _build_params(spec, h_value, s_value, bytes_unit, time_unit, size_unit, extra_params_raw)
    path = build_path(spec, path_value)

    path_missing = spec.path_param_required and not (path_value or "").strip()
    if path_missing:
        st.warning(f"Please fill `{spec.path_param_label}` before running this API.")

    col_run, col_help = st.columns([1, 1])
    run_clicked = col_run.button("Run API", type="primary", key=f"{spec.file_stem}_run", disabled=path_missing)
    help_clicked = col_help.button("Show available columns (`help`)", key=f"{spec.file_stem}_help")

    if help_clicked:
        help_path = spec.help_path or spec.endpoint
        try:
            st.session_state[help_key] = cat_text_request(config, help_path, {"help": "true"})
        except Exception as error:
            render_http_error(error)

    if help_key in st.session_state:
        with st.expander("Available columns", expanded=True):
            st.code(st.session_state[help_key] or "No help text returned.")

    if run_clicked and not path_missing:
        try:
            df_raw = cat_request(config, path, params)
            st.session_state[result_key] = {"df": df_raw, "path": path, "params": dict(params)}
        except Exception as error:
            render_http_error(error)

    if result_key in st.session_state:
        st.caption("Showing the last temporary result saved in this session. Click **Run API** to update it.")
        _render_cat_results(spec, st.session_state[result_key])
    else:
        st.info("Click **Run API** to fetch data from Elasticsearch.")

    dev_params = {"format": "json", **params}
    render_editable_dev_tools(
        config=config,
        key_prefix=f"{spec.file_stem}_devtools",
        default_method="GET",
        default_path=f"/{path}",
        default_params=dev_params,
        default_body="",
    )
    render_official_docs(spec)
