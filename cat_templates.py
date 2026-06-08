from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Templates',
    endpoint='_cat/templates',
    description='Shows index templates configured in the cluster.',
    file_stem='cat_templates',
    path_param_label='Template name pattern',
    path_param_placeholder='Example: logstash-* or *',
    path_param_default='',
    path_param_required=False,
    default_params={'s': 'name'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
