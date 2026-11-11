"""Only the two settlement settings change during the reviewed runtime cutover."""
import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[2] / 'deploy/hetzner/scripts/retire_settlement_workspace.py'
spec = importlib.util.spec_from_file_location('retire_settlement_workspace', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.mark.parametrize('target', ['staging', 'production'])
def test_retirement_preserves_unrelated_credentials_and_configuration(target):
    original = 'UNRELATED_FLAG=true\nCART_TITAN_YMIR_ADMIN_TOKEN=synthetic-secret\n'
    result = module.replacement_text(original, target)
    assert result.startswith(original)
    assert 'CART_TITAN_SETTLEMENT_WORKSPACE_RETIRED=true\n' in result
    assert 'CART_TITAN_SETTLEMENT_ODOO_URL=' + module.URLS[target] + '\n' in result
    assert module.replacement_text(result, target) == result


def test_duplicate_settings_are_rejected_before_any_cutover():
    with pytest.raises(ValueError, match='duplicate_settlement_settings'):
        module.replacement_text('CART_TITAN_SETTLEMENT_WORKSPACE_RETIRED=false\n' * 2, 'staging')
