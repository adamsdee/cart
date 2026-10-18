# Checkout must review a changed delivery charge before payment

## Trigger and observed behavior

The Cart cache release's open-checkout check found that Woo can calculate its shipping total from an unexpired cached quote, then refresh Cart quote metadata during checkout validation without recalculating that total. If staff changed the delivery charge between those two reads, the selected quote amount could differ from the order/payment shipping amount. This was reproduced with isolated fixtures, not a customer payment.

The installed Woo checkout source calculates totals in `WC_Checkout::update_session`, runs `woocommerce_after_checkout_validation`, then creates the order only if there are no error notices. Order creation reads the already-calculated cart shipping total. The Cart plugin's existing revalidation updates session metadata without a changed-price error. These source facts establish why fresh metadata alone is insufficient.

## Baseline reconciliation

All 11 deployed plugin runtime files were rechecked against the approved `cart-titan-woo-plugin-0.1.29-store-pickup-shipping-gate.zip`: all match. The Cart Git repository contained older copies of several files. This branch starts from that approved package, preserves its destination, pickup-address, consultation and provider-hint behavior, and retains the repository's tested legacy shipping-title pickup/locker fallback. The live plugin has not yet changed.

The old `checkout-intent-package-test.php` mock lacked `get_checkout_destination`, which the real session already implements. The user explicitly approved adding only that mock method returning `[]`. That is the only pre-existing test edit in this branch; all assertions remain intact. Additional approved-package checks are copied to new test files, including the broader destination-precedence and pickup-address checks, instead of overwriting the old test.

## Change

Version 0.1.30 checks the native selected Woo shipping-rate cost against the fresh Cart amount. If no native rate is available, it compares the preceding selected quote. A changed or missing amount, or mismatched currency, adds a checkout error, requests a totals refresh, and clears the Woo package-rate cache. The fresh quote remains available for that refresh. The customer reviews the updated total and submits again; an unchanged charge proceeds normally.

This does not set a new price, charge a card, create an order, send a notification or change tax rules. No automatic retry of payment or order creation is introduced. The server rejects this placement attempt before Woo's order/payment path; the browser refresh is for the customer's review.

## Verification and release gate

New tests reproduce the missing guard on 0.1.29, then check increases, decreases, free-to-paid, paid-to-free, unchanged prices and a stale native rate even when cached metadata already agrees. Existing stock, virtual-cart, ingest, provider and consultation checks remain in the suite. Run every PHP script, the full API/frontend suites and build before release.

Deploy the versioned package to a verified Woo staging environment first, check real checkout refresh behavior with isolated test data and disabled external sends, then install the same reviewed artifact live using the normal plugin deployment method. Recheck runtime hashes and existing-order charges. Cache/pricing production promotion remains held until the open-checkout compatibility gate is resolved.

Recovery uses the retained approved 0.1.29 package. It does not rewind orders or change saved rates. Restoring that version also restores the pre-existing changed-price limitation; record that explicitly if recovery is needed.
