from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Indices',
    endpoint='_cat/indices',
    description='Shows index-level health, status, shard counts, document counts, deleted docs, and storage usage.',
    file_stem='cat_indices',
    path_param_label='Index pattern',
    path_param_placeholder='Example: logstash-* or .kibana*',
    path_param_default='',
    path_param_required=False,
    default_params={'bytes': 'b', 's': 'store.size:desc'},
    help_path=None,
    notes=['docs.count is a Lucene-level count and can include nested documents.'],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
