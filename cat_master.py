from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Master',
    endpoint='_cat/master',
    description='Shows the currently elected master node.',
    file_stem='cat_master',
    path_param_label=None,
    path_param_placeholder='',
    path_param_default='',
    path_param_required=False,
    default_params={},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
