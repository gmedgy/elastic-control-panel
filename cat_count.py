from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Count',
    endpoint='_cat/count',
    description='Shows document count for the cluster or for a selected index pattern.',
    file_stem='cat_count',
    path_param_label='Index pattern',
    path_param_placeholder='Example: logstash-* or .kibana*',
    path_param_default='',
    path_param_required=False,
    default_params={},
    help_path=None,
    notes=['Deleted documents that have not yet been merged away are not included in this count.'],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
