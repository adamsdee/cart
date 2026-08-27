<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

if (! class_exists('WP_Error')) {
    final class WP_Error
    {
        private array $messages = [];

        public function add(string $code, string $message): void
        {
            $this->messages[$code][] = $message;
        }

        public function has_errors(): bool
        {
            return $this->messages !== [];
        }

        public function get_error_messages(): array
        {
            $all = [];
            foreach ($this->messages as $messages) {
                foreach ($messages as $message) {
                    $all[] = $message;
                }
            }

            return $all;
        }
    }
}

if (! function_exists('__')) {
    function __(string $value, string $domain = ''): string
    {
        unset($domain);
        return $value;
    }
}

if (! function_exists('wc_add_notice')) {
    function wc_add_notice(string $message, string $type = 'notice'): void
    {
        unset($message, $type);
    }
}

if (! function_exists('WC')) {
    function WC(): object
    {
        global $ct_test_wc;

        return $ct_test_wc;
    }
}

final class CT_Woo_Settings
{
    public function is_enabled(string $key): bool
    {
        return $key === 'enable_quotes';
    }
}

final class CT_Woo_Client {}
final class CT_Woo_Session
{
    public function get_fulfillment_intent(): array
    {
        return ['mode' => 'delivery'];
    }

    public function get_quote_response(): array
    {
        return [];
    }

    public function get_quote_request_fingerprint(): string
    {
        return '';
    }

    public function get_delivery_area_code(): ?string
    {
        return null;
    }

    public function set_quote_response(array $quote): void
    {
        unset($quote);
    }

    public function set_quote_request_fingerprint(string $fingerprint): void
    {
        unset($fingerprint);
    }

    public function set_selected_option(array $option): void
    {
        unset($option);
    }

    public function set_fulfillment_intent(array $intent): void
    {
        unset($intent);
    }
}

final class CT_Woo_Quote_Cache {}

final class CT_Test_Product
{
    public function __construct(
        private string $name,
        private bool $inStock,
        private bool $enoughStock
    ) {
    }

    public function get_name(): string
    {
        return $this->name;
    }

    public function is_in_stock(): bool
    {
        return $this->inStock;
    }

    public function has_enough_stock(int $quantity): bool
    {
        unset($quantity);
        return $this->enoughStock;
    }
}

final class CT_Test_Cart
{
    public function __construct(private array $items)
    {
    }

    public function get_cart(): array
    {
        return $this->items;
    }
}

final class CT_Test_Session
{
    public function get(string $key)
    {
        unset($key);
        return [];
    }
}

$ct_test_wc = (object) [
    'cart' => new CT_Test_Cart([
        'one' => [
            'data' => new CT_Test_Product('Live Item', true, true),
            'quantity' => 1,
        ],
        'two' => [
            'data' => new CT_Test_Product('Sold Out Item', false, false),
            'quantity' => 2,
        ],
    ]),
    'session' => new CT_Test_Session(),
];

require_once dirname(__DIR__) . '/includes/class-ct-woo-checkout.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$checkout = new CT_Woo_Checkout(
    new CT_Woo_Settings(),
    new CT_Woo_Client(),
    new CT_Woo_Session(),
    new CT_Woo_Quote_Cache()
);

$errors = new WP_Error();
$checkout->validate_checkout_before_payment([], $errors);

assert_true($errors->has_errors(), 'checkout should hard-block payment when a cart line is out of stock');
assert_true(
    str_contains(implode(' | ', $errors->get_error_messages()), 'Sold Out Item is now out of stock'),
    'error should clearly say the product is out of stock'
);
assert_true($checkout->disallow_backorders(true, null, 99) === false, 'plugin should always hard-lock backorders');

echo "checkout-stock-lock-test: ok\n";
