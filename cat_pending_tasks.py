from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Pending Tasks',
    endpoint='_cat/pending_tasks',
    description='Shows pending cluster-level tasks waiting in the master queue.',
    file_stem='cat_pending_tasks',
    path_param_label=None,
    path_param_placeholder='',
    path_param_default='',
    path_param_required=False,
    default_params={'s': 'insertOrder'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
