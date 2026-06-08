import streamlit as st

from cat_common import render_official_docs
from es_client import ESConfig, cat_text_request, render_http_error


class _BrowserSpec:
    title = "CAT API Browser"
    endpoint = "_cat"
    description = "Lists the CAT commands exposed by the connected Elasticsearch cluster."
    file_stem = "cat_api_browser"


def render(config: ESConfig) -> None:
    st.header("CAT API Browser")
    st.caption("Endpoint: `GET /_cat`")
    st.write("Lists the CAT commands exposed by the connected Elasticsearch cluster.")

    try:
        text = cat_text_request(config, "_cat")
        st.subheader("Available CAT commands from this cluster")
        st.code(text or "No commands returned.")
        st.info("Use the sidebar to open the dashboard page for each CAT API.")
    except Exception as error:
        render_http_error(error)

    st.divider()
    st.subheader("Dev Tools")
    st.code("GET /_cat", language="http")
    st.code(f"curl -s \"{config.base_url}/_cat\"", language="bash")

    render_official_docs(_BrowserSpec())
