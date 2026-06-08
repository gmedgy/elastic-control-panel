from cat_common import CatApiSpec, render_cat_page
from es_client import ESConfig


SPEC = CatApiSpec(
    title='CAT Snapshots',
    endpoint='_cat/snapshots',
    description='Shows snapshots for a repository. Use _all to list snapshots across repositories when supported by your cluster.',
    file_stem='cat_snapshots',
    path_param_label='Repository',
    path_param_placeholder='Example: my_backup_repo or _all',
    path_param_default='_all',
    path_param_required=True,
    default_params={'s': 'id'},
    help_path=None,
    notes=[],
)


def render(config: ESConfig) -> None:
    render_cat_page(config, SPEC)
