from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ApiDoc:
    url: Optional[str]
    source_label: str
    summary: List[str] = field(default_factory=list)
    useful_for: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)
    important_notes: List[str] = field(default_factory=list)


COMMON_CAT_NOTES = [
    "Most CAT APIs support `help` to list available columns.",
    "Use `h` to select columns and `s` to sort by one or more columns.",
    "Use `format=json` when consuming CAT responses in this dashboard.",
    "Use `bytes`, `size`, and `time` when you need consistent numeric units.",
]

DOCS: Dict[str, ApiDoc] = {
    "cat_api_browser": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat.html",
        source_label="Elasticsearch Guide 6.8 - cat APIs",
        summary=[
            "`/_cat` lists the CAT commands exposed by the cluster.",
            "CAT APIs are compact, aligned, human-oriented views of cluster information.",
        ],
        useful_for=["Discovering available CAT endpoints on the connected cluster."],
        examples=["GET /_cat", "GET /_cat?help"],
        important_notes=COMMON_CAT_NOTES,
    ),
    "cat_aliases": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-alias.html",
        source_label="Elasticsearch Guide 6.8 - cat aliases",
        summary=[
            "Shows currently configured aliases to indices.",
            "Includes the alias name, target index, filter marker, index routing, and search routing.",
        ],
        useful_for=["Finding which aliases point to which indices.", "Checking filtered aliases and routing configuration."],
        examples=["GET /_cat/aliases?v", "GET /_cat/aliases/alias1,alias2?v"],
        important_notes=["Alias names can be supplied as a comma-delimited URL path parameter."],
    ),
    "cat_allocation": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-allocation.html",
        source_label="Elasticsearch Guide 6.8 - cat allocation",
        summary=[
            "Shows how many shards are allocated to each data node.",
            "Shows disk usage and disk availability per node.",
        ],
        useful_for=["Spotting shard imbalance.", "Checking disk pressure by node.", "Finding nodes close to disk watermarks."],
        examples=["GET /_cat/allocation?v", "GET /_cat/allocation?v&bytes=b&s=disk.percent:desc"],
        important_notes=["This is a node-level allocation snapshot, not a full allocation explanation."],
    ),
    "cat_count": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-count.html",
        source_label="Elasticsearch Guide 6.8 - cat count",
        summary=[
            "Shows a quick live document count for the cluster or selected indices.",
            "Can be scoped to a single index or index pattern.",
        ],
        useful_for=["Quickly checking ingestion volume.", "Comparing cluster-wide count with index-specific count."],
        examples=["GET /_cat/count?v", "GET /_cat/count/twitter?v"],
        important_notes=["The count reflects live documents and excludes deleted documents not yet merged away."],
    ),
    "cat_fielddata": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-fielddata.html",
        source_label="Elasticsearch Guide 6.8 - cat fielddata",
        summary=[
            "Shows heap memory currently used by fielddata on data nodes.",
            "Rows are grouped by node and field.",
        ],
        useful_for=["Finding fields that consume fielddata heap.", "Investigating unexpected heap pressure."],
        examples=["GET /_cat/fielddata?v", "GET /_cat/fielddata/body,soul?v", "GET /_cat/fielddata?v&fields=body"],
        important_notes=["High fielddata usage can indicate expensive aggregations or sorting on text fields."],
    ),
    "cat_health": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-health.html",
        source_label="Elasticsearch Guide 6.8 - cat health",
        summary=[
            "Shows a one-line cluster health summary.",
            "Represents the same kind of information exposed by `/_cluster/health` in a compact table.",
        ],
        useful_for=["Fast status checks.", "Watching recovery progress over time.", "Correlating health status with timestamps."],
        examples=["GET /_cat/health?v", "GET /_cat/health?v&ts=false"],
        important_notes=["Use `ts=false` to hide epoch and timestamp columns when they are not needed."],
    ),
    "cat_indices": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-indices.html",
        source_label="Elasticsearch Guide 6.8 - cat indices",
        summary=[
            "Shows a cross-section of each index across nodes.",
            "Includes health, status, shard counts, document counts, deleted docs, and store sizes.",
        ],
        useful_for=["Finding red or yellow indices.", "Ranking indices by document count or storage size.", "Checking primary and replica shard layout."],
        examples=["GET /_cat/indices/twi*?v&s=index", "GET /_cat/indices?v&health=yellow", "GET /_cat/indices?v&s=docs.count:desc"],
        important_notes=["`docs.count` and `docs.deleted` are Lucene-level values and can include hidden nested documents.", "Use `pri` for primary-shard-only index stats."],
    ),
    "cat_master": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-master.html",
        source_label="Elasticsearch Guide 6.8 - cat master",
        summary=["Shows the elected master node ID, host/IP, and node name."],
        useful_for=["Verifying which node is master.", "Checking whether different nodes agree on the master."],
        examples=["GET /_cat/master?v"],
        important_notes=["This is shorter than CAT nodes when you only need master information."],
    ),
    "cat_nodeattrs": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-nodeattrs.html",
        source_label="Elasticsearch Guide 6.8 - cat nodeattrs",
        summary=["Shows custom node attributes, one attribute per row."],
        useful_for=["Checking rack/zone/role attributes used by allocation awareness.", "Auditing custom node metadata."],
        examples=["GET /_cat/nodeattrs?v", "GET /_cat/nodeattrs?v&h=name,pid,attr,value"],
        important_notes=["Default columns include node, host, IP, attribute name, and attribute value."],
    ),
    "cat_nodes": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-nodes.html",
        source_label="Elasticsearch Guide 6.8 - cat nodes",
        summary=[
            "Shows cluster topology and node-level operational data.",
            "Default output includes IP, heap, RAM, CPU/load, role, master marker, and name.",
        ],
        useful_for=["Reviewing node roles.", "Finding high heap, RAM, CPU, load, disk, or file descriptor usage.", "Confirming Elasticsearch/JDK versions across nodes."],
        examples=["GET /_cat/nodes?v", "GET /_cat/nodes?v&h=id,ip,port,v,m", "GET /_cat/nodes?h=ip,port,heapPercent,name"],
        important_notes=["Use `full_id=true` if you need full node IDs instead of abbreviated IDs."],
    ),
    "cat_pending_tasks": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-pending-tasks.html",
        source_label="Elasticsearch Guide 6.8 - cat pending tasks",
        summary=["Shows pending cluster-level tasks in a tabular format."],
        useful_for=["Diagnosing a busy or stuck master queue.", "Checking mapping updates and cluster-state operations waiting to run."],
        examples=["GET /_cat/pending_tasks?v"],
        important_notes=["Related structured API: `/_cluster/pending_tasks`."],
    ),
    "cat_plugins": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-plugins.html",
        source_label="Elasticsearch Guide 6.8 - cat plugins",
        summary=["Shows installed plugins per node, including component, version, and description when requested."],
        useful_for=["Checking plugin consistency across nodes.", "Finding plugin versions during upgrade or troubleshooting."],
        examples=["GET /_cat/plugins?v&s=component&h=name,component,version,description"],
        important_notes=["Plugin rows span nodes; sort by component or node name for easier comparison."],
    ),
    "cat_recovery": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-recovery.html",
        source_label="Elasticsearch Guide 6.8 - cat recovery",
        summary=[
            "Shows shard recoveries, including ongoing and previously completed recoveries.",
            "Recovery can be local store, peer, or snapshot-based.",
        ],
        useful_for=["Watching shard movement.", "Checking snapshot restore progress.", "Investigating slow peer recovery."],
        examples=["GET /_cat/recovery?v", "GET /_cat/recovery?v&h=i,s,t,ty,st,shost,thost,f,fp,b,bp"],
        important_notes=["Files and bytes copied are real-time measurements for active recoveries."],
    ),
    "cat_repositories": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-repositories.html",
        source_label="Elasticsearch Guide 6.8 - cat repositories",
        summary=["Shows snapshot repositories registered in the cluster and their type."],
        useful_for=["Checking available snapshot repositories before listing snapshots.", "Verifying repository type such as fs or s3."],
        examples=["GET /_cat/repositories?v"],
        important_notes=["Use CAT snapshots with a repository name after confirming repositories here."],
    ),
    "cat_segments": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-segments.html",
        source_label="Elasticsearch Guide 6.8 - cat segments",
        summary=["Shows low-level Lucene segment information for index shards."],
        useful_for=["Inspecting segment counts and segment sizes.", "Understanding deleted docs at segment level.", "Troubleshooting merge behavior."],
        examples=["GET /_cat/segments?v", "GET /_cat/segments/test,test1?v"],
        important_notes=["Segment document counts are Lucene-level values and may include hidden nested documents."],
    ),
    "cat_shards": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-shards.html",
        source_label="Elasticsearch Guide 6.8 - cat shards",
        summary=[
            "Shows which nodes contain which shards.",
            "Includes primary/replica marker, state, docs, store, IP, and node information.",
        ],
        useful_for=["Finding unassigned shards and their reasons.", "Checking relocation and initialization.", "Mapping index shards to nodes."],
        examples=["GET /_cat/shards", "GET /_cat/shards/twitt*", "GET /_cat/shards?h=index,shard,prirep,state,unassigned.reason"],
        important_notes=["Unassigned reasons include allocation failures, node departures, restores, replica additions, and reroute cancellations."],
    ),
    "cat_snapshots": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-snapshots.html",
        source_label="Elasticsearch Guide 6.8 - cat snapshots",
        summary=["Shows snapshots that belong to a specific repository."],
        useful_for=["Checking snapshot success/failure status.", "Reviewing snapshot duration and shard counts."],
        examples=["GET /_cat/snapshots/repo1?v&s=id"],
        important_notes=["Use `/_cat/repositories` first to discover repository names."],
    ),
    "cat_tasks": ApiDoc(
        url="https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cat-tasks",
        source_label="Elastic API docs - cat tasks",
        summary=["Shows currently running tasks in compact CAT format."],
        useful_for=["Finding long-running tasks.", "Filtering tasks by action, node, or parent task ID."],
        examples=["GET /_cat/tasks?v", "GET /_cat/tasks?v&detailed=true"],
        important_notes=["The Elasticsearch 6.8 guide page does not expose a dedicated cat-tasks HTML page; this dashboard links the current Elastic API reference for this endpoint.", "For structured application use, prefer the JSON task management API (`/_tasks`)."],
    ),
    "cat_templates": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-templates.html",
        source_label="Elasticsearch Guide 6.8 - cat templates",
        summary=["Shows existing index templates, index patterns, order, and version."],
        useful_for=["Reviewing template precedence.", "Checking whether a template has a version value.", "Filtering templates by name or pattern."],
        examples=["GET /_cat/templates?v&s=name", "GET /_cat/templates/template*"],
        important_notes=["A template name or pattern can be added to the URL path to filter results."],
    ),
    "cat_thread_pool": ApiDoc(
        url="https://www.elastic.co/guide/en/elasticsearch/reference/6.8/cat-thread-pool.html",
        source_label="Elasticsearch Guide 6.8 - cat thread pool",
        summary=[
            "Shows cluster-wide thread-pool statistics per node.",
            "Default stats include active, queue, and rejected counts for thread pools.",
        ],
        useful_for=["Detecting search/write pressure.", "Finding queued or rejected work.", "Inspecting thread-pool configuration and completion counts."],
        examples=["GET /_cat/thread_pool", "GET /_cat/thread_pool/generic?v&h=id,name,active,rejected,completed"],
        important_notes=["Thread pool filters are comma-separated regular expressions matched against pool names."],
    ),
}


def get_doc_info(file_stem: str) -> Optional[ApiDoc]:
    return DOCS.get(file_stem)
