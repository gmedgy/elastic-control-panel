from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Fielddata',
    endpoint='_cat/fielddata',
    description='Shows fielddata memory usage by node and field.',
    file_stem='cat_fielddata',
    path_param_label='Field pattern',
    path_param_placeholder='Example: user.keyword or *',
    path_param_default='',
    path_param_required=False,
    default_params={'bytes': 'b', 's': 'size:desc'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
