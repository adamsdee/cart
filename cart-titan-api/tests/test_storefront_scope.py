from app.services.storefront_scope import BUYBETTER_SHOPIFY_STORE_CODE, STORE_OPTIONS, STORE_VALUES, canonicalize_store_code


def test_store_options_expose_canonical_surface_split() -> None:
    assert {option["value"] for option in STORE_OPTIONS} == STORE_VALUES
    assert {option["value"] for option in STORE_OPTIONS} == {"trr", "uby", BUYBETTER_SHOPIFY_STORE_CODE}


def test_canonicalize_store_code_promotes_legacy_shopify_rows() -> None:
    assert canonicalize_store_code("uby", "shopify") == BUYBETTER_SHOPIFY_STORE_CODE
    assert canonicalize_store_code("buybetter", "shopify") == BUYBETTER_SHOPIFY_STORE_CODE
    assert canonicalize_store_code("buybetter_shopify", "shopify") == BUYBETTER_SHOPIFY_STORE_CODE


def test_canonicalize_store_code_leaves_woo_surfaces_as_is() -> None:
    assert canonicalize_store_code("uby", "woocommerce") == "uby"
    assert canonicalize_store_code("trr", "woocommerce") == "trr"
    assert canonicalize_store_code("trr", None) == "trr"
