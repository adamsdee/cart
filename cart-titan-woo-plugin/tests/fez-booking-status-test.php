<?php
declare(strict_types=1);
$cached_status = false;
function get_transient($key) { return $GLOBALS['cached_status']; }
function set_transient($key, $value, $ttl): void { /* Isolated status fixture only. */ }
require __DIR__ . '/order-admin-column-test.php';
$order = new WC_Order(['_ct_locker_location_code' => 'abuja_apo_ap_locker']);
function status_summary(array $status): string {
    $GLOBALS['cached_status'] = $status;
    return $GLOBALS['admin_with_status']->build_fulfillment_summary($GLOBALS['order'])['secondary'];
}
$status = ['current_status' => 'ready', 'latest_provider_status_code' => 'Success', 'provider_order_submissions' => [
    ['submission_status' => 'succeeded', 'provider_reference' => 'FEZ-FIXTURE'],
]];
assert_true(str_contains(status_summary($status), 'FEZ: Booked / FEZ-FIXTURE'), 'Envelope success is a booking receipt only');
$status['provider_order_submissions'][0]['provider_reference'] = '';
assert_true(str_contains(status_summary($status), 'Outcome unknown'), 'No reference cannot be presented as booked');
$status['provider_order_submissions'][0]['submission_status'] = 'unknown';
assert_true(str_contains(status_summary($status), 'review before retrying'), 'Uncertain outcome requires review');
assert_true(str_contains(status_summary(['lookup_unavailable' => true]), 'Status unavailable'), 'Lookup outage is not absence');
assert_true(str_contains(status_summary(['booking_block_reasons' => ['missing_positive_line_total']]), 'Blocked / Missing Positive Line Total'), 'Commercial hold visible');
assert_true(str_contains(status_summary(['is_actionable' => false]), 'Blocked / Order is on hold'), 'Business hold visible');
assert_true(str_contains(status_summary([]), 'Awaiting booking trigger'), 'Not yet requested is separate from failure');
echo "fez-booking-status-test: ok\n";
