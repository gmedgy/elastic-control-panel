from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Nodes',
    endpoint='_cat/nodes',
    description='Shows node-level information such as roles, heap, RAM, CPU, load, uptime, and name.',
    file_stem='cat_nodes',
    path_param_label=None,
    path_param_placeholder='',
    path_param_default='',
    path_param_required=False,
    default_params={'bytes': 'b', 's': 'name'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
