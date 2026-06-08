from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Allocation',
    endpoint='_cat/allocation',
    description='Shows shard allocation and disk usage per data node.',
    file_stem='cat_allocation',
    path_param_label='Node filter',
    path_param_placeholder='Example: node-name, node-id, 10.0.0.1',
    path_param_default='',
    path_param_required=False,
    default_params={'bytes': 'b', 's': 'disk.percent:desc'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
