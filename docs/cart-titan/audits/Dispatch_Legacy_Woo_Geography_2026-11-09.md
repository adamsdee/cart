# Legacy Woo source identity — staging qualification correction

9 November2026. Required follow-through for the dispatch release, before production promotion.

Native staging verification exposed a pre-existing ownership mismatch: historical Cart orders retain storefront_code=woocommerce, while their active reference areas use store_code=uby/trr. The existing native mapping picker returned zero items even for Ikoyi; source replay could also retain stale Interstate metadata. The initial production PR69 was returned to Draft and its obsolete CI cancelled; production remains on the previous accepted build.

The existing geographical service now resolves the legacy platform identity only when there are no owned area records and all active matching store records agree on state and geographical coverage. Owned catalogues, retired legacy catalogues and conflicts remain authoritative; unknown sources receive no fallback. The picker, its update validator, ingestion/replay and backfill reuse this boundary. Explicit payload store_code is honoured during replay. No source identity, area master, pricing rule, charge, service or assignment is rewritten by this lookup.

This is a small extension of the existing backfill consensus rule: four runtime files, native endpoint/replay regression cases, no schema, dependency, interface or deployment-framework addition. The exact empty-picker failure reproduces against the initial candidate. Corrected native tests verify mapping visibility/update and sparse replay, plus rejection of conflicting or retired catalogues. All normal PR, staging and production gates remain mandatory.
