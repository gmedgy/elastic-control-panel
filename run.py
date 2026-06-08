import streamlit as st
import streamlit.components.v1 as components

from es_client import sidebar_connection
from cluster_health_monitor import render as render_cluster_health_monitor
from node_properties_dashboard import render as render_node_properties
from index_properties_dashboard import render as render_index_properties
from records_viewer import render as render_records_viewer
from cat_api_browser import render as render_api_browser
from cat_aliases import render as render_aliases
from cat_allocation import render as render_allocation
from cat_count import render as render_count
from cat_fielddata import render as render_fielddata
from cat_health import render as render_health
from cat_indices import render as render_indices
from cat_master import render as render_master
from cat_nodeattrs import render as render_nodeattrs
from cat_nodes import render as render_nodes
from cat_pending_tasks import render as render_pending_tasks
from cat_plugins import render as render_plugins
from cat_recovery import render as render_recovery
from cat_repositories import render as render_repositories
from cat_segments import render as render_segments
from cat_shards import render as render_shards
from cat_snapshots import render as render_snapshots
from cat_tasks import render as render_tasks
from cat_templates import render as render_templates
from cat_thread_pool import render as render_thread_pool


PAGES = {
    "Cluster Health Monitor": render_cluster_health_monitor,
    "Node Properties Dashboard": render_node_properties,
    "Index Properties Dashboard": render_index_properties,
    "Index Records Viewer": render_records_viewer,
    "CAT API Browser": render_api_browser,
    "CAT Aliases": render_aliases,
    "CAT Allocation": render_allocation,
    "CAT Count": render_count,
    "CAT Fielddata": render_fielddata,
    "CAT Health": render_health,
    "CAT Indices": render_indices,
    "CAT Master": render_master,
    "CAT Node Attributes": render_nodeattrs,
    "CAT Nodes": render_nodes,
    "CAT Pending Tasks": render_pending_tasks,
    "CAT Plugins": render_plugins,
    "CAT Recovery": render_recovery,
    "CAT Repositories": render_repositories,
    "CAT Segments": render_segments,
    "CAT Shards": render_shards,
    "CAT Snapshots": render_snapshots,
    "CAT Tasks": render_tasks,
    "CAT Templates": render_templates,
    "CAT Thread Pool": render_thread_pool,
}


st.set_page_config(
    page_title="Elasticsearch CAT Dashboard",
    layout="wide",
)

st.title("Elasticsearch CAT Dashboard")
st.caption("Modular Streamlit dashboard for Elasticsearch 6.8.x CAT APIs")

config = sidebar_connection()

st.sidebar.header("Dashboard")
page_name = st.sidebar.radio("Select API", list(PAGES.keys()))

st.sidebar.header("Refresh")
auto_refresh = st.sidebar.checkbox("Enable auto-refresh", value=False)
refresh_seconds = st.sidebar.number_input("Auto-refresh seconds", min_value=5, max_value=3600, value=30)
manual_refresh = st.sidebar.button("Clear cache / refresh")

if manual_refresh:
    st.cache_data.clear()

if auto_refresh:
    components.html(
        f"""
        <script>
        setTimeout(function() {{
            window.parent.location.reload();
        }}, {int(refresh_seconds) * 1000});
        </script>
        """,
        height=0,
    )

PAGES[page_name](config)
