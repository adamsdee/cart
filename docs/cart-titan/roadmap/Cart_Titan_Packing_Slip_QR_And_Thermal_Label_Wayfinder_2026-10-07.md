# Cart Titan Packing Slip QR And Thermal Label Wayfinder 2026-10-07

## Current Finding

Cart Titan packing slips generated Letter-size PDFs only.

The QR code encoded the source order reference, for example a Woo order number. It did not encode a Cart Titan order-detail URL, so scanning it did not open the protected order detail page.

## Decision

Use the Brother QL-1110NWB with 4x6 adhesive labels and 4-inch continuous adhesive roll support.

Cart Titan needs a separate 4x6 packing-slip mode for this printer. The current Letter packing slip remains available for normal paper.

The QR code should contain a protected Cart Titan order-detail URL:

```text
https://orders.buybetter.ng/orders/<cart_titan_order_uuid>
```

That URL authenticates through the normal Cart Titan staff session. If the staff member is logged in, the order opens. If not, Cart Titan shows login and then renders the same order detail after successful login.

## Non-Negotiable Rule

Do not put authentication tokens, bearer tokens, one-time login tokens, or session secrets inside printed QR codes.

Printed paper is not a safe place for secrets.

## KISS Scope

Implement the internal UUID URL first.

This uses the existing order-detail route and avoids adding a new lookup resolver before the packing-slip QR works.

The visible printed order number remains the human order number. The QR payload is the internal protected URL.

## Tickets

- [CT-018.7 Lock packing-slip QR order-detail contract](../tickets/CT-018.7-lock-packing-slip-qr-order-detail-contract.md)
- [CT-018.8 Generate protected order-detail QR URLs on packing slips](../tickets/CT-018.8-generate-protected-order-detail-qr-urls-on-packing-slips.md)
- [CT-018.9 Add Brother QL-1110NWB 4x6 packing-slip mode](../tickets/CT-018.9-add-brother-ql-1110nwb-4x6-packing-slip-mode.md)
- [CT-018.10 Prove QR scan auth and thermal print fit](../tickets/CT-018.10-prove-qr-scan-auth-and-thermal-print-fit.md)

## Done Means

- QR scans open the Cart Titan order detail page.
- Logged-out scans require normal staff login, not a printed token.
- Letter packing slips still work.
- 4x6 adhesive label packing slips fit the Brother QL-1110NWB target without clipping.
- Long wholesale orders paginate or split cleanly instead of shrinking into unreadable text.

## 22 October 2026 — Continuous paper confirmed

The user confirmed continuous-roll media and requested one growing Cart slip per
order rather than six-inch pagination. Track the missing continuous format in
[CT-018.12](../tickets/CT-018.12-continuous-roll-packing-slips.md). It reuses the
approved four-inch artwork and existing printing workflow; Woo is outside this
follow-up. Pre-cut label support remains available for that distinct paper type.
