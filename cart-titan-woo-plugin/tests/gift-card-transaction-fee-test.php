<?php
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function add_action(string $hook, mixed $callback, int $priority = 10): void { $GLOBALS['hooks'][$hook] = [$callback, $priority]; }
function wc_get_price_decimals(): int { return 2; }
function YITH_YWGC(): object { return $GLOBALS['gift_provider']; }
function expect(bool $condition, string $message): void { if (!$condition) { throw new RuntimeException($message); } }
$GLOBALS['gift_provider'] = new class {
    public function get_gift_card_by_code(string $code): object|false {
        return $code === 'gift' ? new class { public function exists(): bool { return true; } } : false;
    }
};
final class FeeCart {
    public array $fees;
    public function __construct(public float $goods, public float $shipping, public float $credit, public float $used, public string $code = 'gift') {
        $this->fees = ['transaction-fees' => (object)['id'=>'transaction-fees','name'=>'Transaction fees','amount'=>($goods+$shipping)*0.015+100,'taxable'=>true,'tax_class'=>''],
        'packing' => (object)['id'=>'packing','name'=>'Packing','amount'=>50,'taxable'=>false,'tax_class'=>'']];
    }
    public function get_coupons(): array { return [$this->code => new class($this->code, $this->credit) {
        public function __construct(private string $code, private float $amount) {}
        public function get_code(): string { return $this->code; }
        public function get_amount(): float { return $this->amount; }
    }]; }
    public function get_coupon_discount_amount(string $code, bool $exclude_tax = true): float { return $this->used; }
    public function get_cart_contents_total(): float { return $this->goods; }
    public function get_shipping_total(): float { return $this->shipping; }
    public function fees_api(): self { return $this; }
    public function get_fees(): array { return $this->fees; }
    public function set_fees(array $fees): void { $this->fees=$fees; }
}
require dirname(__DIR__).'/includes/class-ct-woo-gift-card-fees.php';
$adapter=new CT_Woo_Gift_Card_Fees();
$adapter->register();
expect($GLOBALS['hooks']['woocommerce_cart_calculate_fees'] === [[$adapter,'adjust_transaction_fee'],20], 'Adjustment must run after existing surcharge and before final totals');
foreach ([
    [0,0,32916.8,31275,0],
    [5000,0,15000,15000,175],
    [0,3000,22000,20000,115],
    [0,3000,23000,20000,0],
    [0,3000,24000,20000,0],
    [1000,0,15000,15000,115],
    [200000,0,15000,15000,3100],
] as [$goods,$shipping,$credit,$used,$expected]) {
    $cart=new FeeCart($goods,$shipping,$credit,$used);
    $adapter->adjust_transaction_fee($cart);
    expect((float)($cart->fees['transaction-fees']->amount??0)===(float)$expected, 'Gift-card cash remainder fee is incorrect');
    expect($cart->fees['packing']->amount===50, 'Unrelated fee must remain untouched');
    expect($cart->credit===(float)$credit && $cart->used===(float)$used, 'Fee adapter must not debit or rewrite credit');
    $first=serialize($cart->fees);
    $adapter->adjust_transaction_fee($cart);
    expect(serialize($cart->fees)===$first, 'Repeated calculation must not compound fees');
}
$cart=new FeeCart(5000,0,15000,15000,'ordinary-coupon');
$before=serialize($cart->fees);$adapter->adjust_transaction_fee($cart);
expect(serialize($cart->fees)===$before, 'Non-gift coupons must retain existing checkout behaviour');
$cart=new FeeCart(5000,0,15000,15000);unset($cart->fees['transaction-fees']);
$adapter->adjust_transaction_fee($cart);
expect(!isset($cart->fees['transaction-fees']), 'Do not introduce a fee when the existing surcharge is disabled');
echo "gift-card-transaction-fee-test: ok\n";
