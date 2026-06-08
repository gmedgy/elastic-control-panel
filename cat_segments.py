from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Segments',
    endpoint='_cat/segments',
    description='Shows Lucene segment information for indices and shards.',
    file_stem='cat_segments',
    path_param_label='Index pattern',
    path_param_placeholder='Example: logstash-* or .kibana*',
    path_param_default='',
    path_param_required=False,
    default_params={'bytes': 'b', 's': 'index,shard'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
