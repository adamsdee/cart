# CT-018 Cart Titan operational handover hardening

## Scope

Make Cart Titan safer for the live order-processing handover by tightening printed-document truth, QR behavior, reprint behavior, pickup address handling, and thermal-label support.

## Blocking Edges

- reinforces `CT-003`
- reinforces `CT-004`
- reinforces `CT-005`
- reinforces `CT-006.5`
- reinforces `CT-007`
- reinforces `CT-014`
- reinforces `CT-017`
- blocks `CT-018.7`
- blocks `CT-018.8`
- blocks `CT-018.9`
- blocks `CT-018.10`

## Child Tickets

- [CT-018.7 Lock packing-slip QR order-detail contract](CT-018.7-lock-packing-slip-qr-order-detail-contract.md)
- [CT-018.8 Generate protected order-detail QR URLs on packing slips](CT-018.8-generate-protected-order-detail-qr-urls-on-packing-slips.md)
- [CT-018.9 Add Brother QL-1110NWB 4x6 packing-slip mode](CT-018.9-add-brother-ql-1110nwb-4x6-packing-slip-mode.md)
- [CT-018.10 Prove QR scan auth and thermal print fit](CT-018.10-prove-qr-scan-auth-and-thermal-print-fit.md)

## Acceptance Criteria

- [x] packing-slip QR codes open the protected Cart Titan order detail page without printed auth secrets
- [x] packing slips support a Brother QL-1110NWB-compatible 4x6 thermal-label mode while keeping Letter output available

## Success

The team can scan packing slips into Cart Titan order detail, use normal staff login for access control, and print either Letter slips or 4x6 labels without changing the existing default print flow.
