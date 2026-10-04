from pathlib import Path


def test_remote_deploy_clears_storefront_config_cache_after_data_steps() -> None:
    script = Path(__file__).resolve().parents[2] / "deploy" / "hetzner" / "scripts" / "remote_deploy.sh"
    content = script.read_text()

    assert 'redis-cli --scan --pattern "storefront_config:*"' in content
    assert "clear_storefront_config_cache" in content

    backfill_position = content.index("cart-titan-backfill-order-delivery-mappings --apply")
    cache_clear_position = content.rindex("clear_storefront_config_cache")
    runtime_stack_position = content.index('echo "==> applying cart titan runtime stack"')

    assert backfill_position < cache_clear_position < runtime_stack_position
