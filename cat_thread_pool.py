from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Thread Pool',
    endpoint='_cat/thread_pool',
    description='Shows thread pool statistics by node and thread pool type.',
    file_stem='cat_thread_pool',
    path_param_label='Thread pool filter',
    path_param_placeholder='Example: search,bulk,write or *',
    path_param_default='',
    path_param_required=False,
    default_params={'s': 'node_name,name'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
