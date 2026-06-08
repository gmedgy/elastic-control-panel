from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Node Attributes',
    endpoint='_cat/nodeattrs',
    description='Shows custom node attributes configured in the cluster.',
    file_stem='cat_nodeattrs',
    path_param_label=None,
    path_param_placeholder='',
    path_param_default='',
    path_param_required=False,
    default_params={'s': 'node,attr'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
