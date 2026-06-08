from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Aliases',
    endpoint='_cat/aliases',
    description='Shows index aliases, including alias name, target index, filter, and routing information.',
    file_stem='cat_aliases',
    path_param_label='Alias pattern',
    path_param_placeholder='Example: logs-* or _all',
    path_param_default='',
    path_param_required=False,
    default_params={'s': 'alias,index'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
