# Elasticsearch 6.8 CAT Dashboard

A modular Python Streamlit dashboard for Elasticsearch 6.8.x. It visualizes Elasticsearch CAT APIs, cluster health, node properties, index properties, and records stored inside indices.

The app is designed for internal operational visibility and troubleshooting. It keeps temporary results in the browser session and refreshes data only when you click the relevant **Run** button.

## Features

- CAT API dashboard pages for Elasticsearch 6.8.x.
- Cluster Health Monitor with topology graph and health summary.
- Node Properties Dashboard for node-level CPU, JVM, heap, disk, roles, plugins, modules, and thread-pool details.
- Index Properties Dashboard for index-level settings, mappings, shards, docs, storage, cache, fielddata, translog, and search/indexing stats.
- Index Records Viewer with editable query body, `@timestamp` filter, source-field selector, table view, raw JSON view, and CSV export.
- Kibana Console-like Dev Tools section on CAT pages.
- `.env` support for Elasticsearch host, username, password, TLS verification, and timeout.

## Requirements

- Python 3.9 or newer is recommended.
- Elasticsearch 6.8.x endpoint reachable from the machine running Streamlit.
- Network/firewall access to the Elasticsearch HTTP port, usually `9200`.

## Quick start

Clone the repository:

```bash
git clone https://github.com/YOUR-USERNAME/es-cat-dashboard.git
cd es-cat-dashboard
```

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create your local environment file:

```bash
cp .env.example .env
nano .env
```

Example `.env`:

```dotenv
ELASTICSEARCH_HOST=http://localhost:9200
ELASTICSEARCH_USERNAME=
ELASTICSEARCH_PASSWORD=
ELASTICSEARCH_VERIFY_TLS=true
ELASTICSEARCH_TIMEOUT=15
```

Run the app:

```bash
python -m streamlit run run.py
```

Open the Streamlit URL, usually:

```text
http://localhost:8501
```

## Run on a different port

```bash
python -m streamlit run run.py --server.port 8502 --server.address 0.0.0.0
```

Open:

```text
http://YOUR-SERVER-IP:8502
```

## Run in the background

```bash
nohup python -m streamlit run run.py --server.port 8502 --server.address 0.0.0.0 > streamlit-8502.log 2>&1 &
```

Check logs:

```bash
tail -f streamlit-8502.log
```

Stop the process:

```bash
pkill -f "streamlit run run.py"
```

## Run multiple instances

Use a different port per instance:

```bash
nohup python -m streamlit run run.py --server.port 8501 --server.address 0.0.0.0 > streamlit-8501.log 2>&1 &
nohup python -m streamlit run run.py --server.port 8502 --server.address 0.0.0.0 > streamlit-8502.log 2>&1 &
nohup python -m streamlit run run.py --server.port 8503 --server.address 0.0.0.0 > streamlit-8503.log 2>&1 &
```

For different Elasticsearch clusters, create separate folders or separate deployment environments, each with its own `.env` file.

## Configuration

The app reads connection defaults from `.env`. These values are used as default values in the Streamlit sidebar and can still be overridden from the UI.

| Variable | Description | Example |
|---|---|---|
| `ELASTICSEARCH_HOST` | Elasticsearch base URL | `http://localhost:9200` |
| `ELASTICSEARCH_USERNAME` | Optional username | `elastic` |
| `ELASTICSEARCH_PASSWORD` | Optional password | `changeme` |
| `ELASTICSEARCH_VERIFY_TLS` | Verify TLS certificate | `true` or `false` |
| `ELASTICSEARCH_TIMEOUT` | Request timeout in seconds | `15` |

Supported aliases are also accepted: `ELASTICSEARCH_URL`, `ES_HOST`, `ES_URL`, `ELASTICSEARCH_USER`, `ES_USER`, `ES_USERNAME`, `ES_PASSWORD`, `ES_VERIFY_TLS`, and `ES_TIMEOUT`.

## Pages

### Cluster Health Monitor

Combines several APIs into a broad operational overview:

- `GET /_cluster/health?level=indices`
- `GET /_cat/nodes`
- `GET /_cat/allocation`
- `GET /_cat/indices`
- `GET /_cat/shards`
- `GET /_cat/master`
- `GET /_cat/pending_tasks`
- `GET /_cat/tasks`
- `GET /_cat/thread_pool`
- `GET /_cat/recovery`
- `GET /_nodes/stats/os,process,jvm,fs,thread_pool,transport,http,indices,breaker`

### Node Properties Dashboard

Shows detailed node properties using:

- `GET /_nodes`
- `GET /_nodes/stats/os,process,jvm,fs,thread_pool,transport,http,indices,breaker`
- `GET /_cat/nodes`
- `GET /_cat/allocation`

### Index Properties Dashboard

Shows detailed index properties using:

- `GET /{index}/_stats?level=indices`
- `GET /{index}/_settings`
- `GET /{index}/_mapping`
- `GET /_cat/indices/{index}`
- `GET /_cat/shards/{index}`

### Index Records Viewer

Lets you search and browse records stored in indices using:

- `GET /_cat/indices`
- `POST /{index}/_search`

Useful controls include timestamp filtering, field selection, JSON query editing, table view, raw JSON, and CSV export.

### CAT API pages

Each CAT API page is implemented in a separate Python file and imported by `run.py`.

Included CAT pages:

- `/_cat`
- `/_cat/aliases`
- `/_cat/allocation`
- `/_cat/count`
- `/_cat/fielddata`
- `/_cat/health`
- `/_cat/indices`
- `/_cat/master`
- `/_cat/nodeattrs`
- `/_cat/nodes`
- `/_cat/pending_tasks`
- `/_cat/plugins`
- `/_cat/recovery`
- `/_cat/repositories`
- `/_cat/segments`
- `/_cat/shards`
- `/_cat/snapshots/{repository}`
- `/_cat/tasks`
- `/_cat/templates`
- `/_cat/thread_pool`

## Project structure

```text
.
├── run.py
├── es_client.py
├── dev_tools.py
├── cluster_health_monitor.py
├── node_properties_dashboard.py
├── index_properties_dashboard.py
├── records_viewer.py
├── cat_common.py
├── docs_catalog.py
├── cat_*.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Development workflow

Create a feature branch:

```bash
git checkout -b feature/my-change
```

Run a syntax check:

```bash
python -m compileall .
```

Run the app locally:

```bash
python -m streamlit run run.py
```

Commit your changes:

```bash
git add .
git commit -m "Add my change"
git push origin feature/my-change
```

## Security notes

- Do not commit `.env` or real passwords.
- Use read-only Elasticsearch credentials when possible.
- Avoid exposing the Streamlit port directly to the internet without authentication or a reverse proxy.
- Be careful with the Dev Tools page because it can send requests to your Elasticsearch cluster.

## Troubleshooting

### `streamlit: command not found`

Use Python module execution:

```bash
python -m streamlit run run.py
```

Or install dependencies again:

```bash
python -m pip install -r requirements.txt
```

### Cannot connect to Elasticsearch

Check the `.env` host value, firewall rules, username/password, TLS setting, and whether Elasticsearch is listening on the expected port.

### TLS certificate error

For internal/self-signed certificates, set this in `.env`:

```dotenv
ELASTICSEARCH_VERIFY_TLS=false
```

## Notes

CAT APIs are designed for human-readable operational output. For production application logic, prefer structured Elasticsearch APIs such as `_cluster/health`, `_nodes/stats`, `_stats`, `_count`, and `_search`.
