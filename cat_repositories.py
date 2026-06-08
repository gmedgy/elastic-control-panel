from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Repositories',
    endpoint='_cat/repositories',
    description='Shows registered snapshot repositories.',
    file_stem='cat_repositories',
    path_param_label=None,
    path_param_placeholder='',
    path_param_default='',
    path_param_required=False,
    default_params={'s': 'id'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
