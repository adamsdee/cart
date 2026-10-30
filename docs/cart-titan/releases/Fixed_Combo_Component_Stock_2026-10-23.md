# Fixed combo component stock — candidate release

Base: Cart main cbfcb6f; Woo approved 0.1.37 invoice-font/barcode baseline retained. Candidate 0.1.38 adds one fixed-combo module. Version-2 component-inventory recipes opt in; old version-1 recipes remain unchanged. Source batch specification and tickets are in Ymir `docs/cart-titan/wayfinders/Skin_Concern_Combos_2026-10-22.md`, CT-021.8–.12.

Each native fixed Odoo group has one required unit. A normal Woo cart adds the priced parent and zero-priced linked component rows. Native Woo holds, reductions and cancellation restoration operate on physical components; the parent derives its quantity/status from component stock. Shared components aggregate across combos and standalone purchases. Component prices remain independent because included cart products are cloned before setting their cart price to zero.

Checkout stores native recipe IDs on the parent and links component stock rows. Cart's normal relay retains component names, quantities and barcodes for picking. Ymir's native Woo webhook import suppresses only identified operational children and reconstructs linked native Odoo sale components once. Parent partial refunds add zero-priced refund children and restore them through Woo's native refund function; repeated delivery of the same refund is recorded on that refund. Stock updates do not untrash combos.

Tests: isolated native Woo checkout/payment/stock/cancel/partial-refund tests use synthetic products, hide them from catalog discovery and trash all test products afterward. A separate real Odoo-recipe end-to-end canary must pass before production source products are created. The existing 21 PHP regression scripts retain their assertions; six item fixtures gain the native `get_meta` interface used by the relay.

Status: candidate only. Production publication and the source sheet gate remain pending.
