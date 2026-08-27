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

if (! function_exists('esc_html__')) {
    function esc_html__(string $value, string $domain = ''): string
    {
        unset($domain);
        return $value;
    }
}

if (! function_exists('esc_html')) {
    function esc_html(string $value): string
    {
        return $value;
    }
}

if (! function_exists('esc_attr')) {
    function esc_attr(string $value): string
    {
        return $value;
    }
}

if (! function_exists('checked')) {
    function checked($checked, $current = true, bool $display = true): string
    {
        $result = ((string) $checked === (string) $current) ? 'checked="checked"' : '';
        if ($display) {
            echo $result;
        }

        return $result;
    }
}

if (! function_exists('is_checkout')) {
    function is_checkout(): bool
    {
        return true;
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

final class CT_Woo_Client
{
    public int $quote_requests = 0;

    public function request_quote(array $payload): array
    {
        unset($payload);
        $this->quote_requests++;
        throw new RuntimeException('Virtual-only carts must not request Cart Titan quotes.');
    }
}

final class CT_Woo_Session
{
    public array $selected_option = ['stale' => true];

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
        $this->selected_option = $option;
    }

    public function set_fulfillment_intent(array $intent): void
    {
        unset($intent);
    }
}

final class CT_Woo_Quote_Cache {}

final class CT_Test_Product
{
    public function __construct(private bool $in_stock = true)
    {
    }

    public function get_name(): string
    {
        return 'Digital Gift Card';
    }

    public function needs_shipping(): bool
    {
        return false;
    }

    public function is_virtual(): bool
    {
        return true;
    }

    public function is_in_stock(): bool
    {
        return $this->in_stock;
    }

    public function has_enough_stock(int $quantity): bool
    {
        unset($quantity);
        return $this->in_stock;
    }
}

final class CT_Test_Cart
{
    public function __construct(private bool $in_stock = true)
    {
    }

    public function needs_shipping(): bool
    {
        return false;
    }

    public function get_cart(): array
    {
        return [
            'gift-card' => [
                'data' => new CT_Test_Product($this->in_stock),
                'quantity' => 1,
            ],
        ];
    }
}

final class CT_Test_Shippable_Cart
{
    public function needs_shipping(): bool
    {
        return true;
    }

    public function get_cart(): array
    {
        return [
            'shippable-item' => [
                'data' => new CT_Test_Product(),
                'quantity' => 1,
            ],
        ];
    }
}

$ct_test_wc = (object) [
    'cart' => new CT_Test_Cart(),
    'session' => new class {
        public function get(string $key)
        {
            unset($key);
            return [];
        }
    },
];

require_once dirname(__DIR__) . '/includes/class-ct-woo-checkout.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$client = new CT_Woo_Client();
$session = new CT_Woo_Session();
$checkout = new CT_Woo_Checkout(
    new CT_Woo_Settings(),
    $client,
    $session,
    new CT_Woo_Quote_Cache()
);

ob_start();
$checkout->render_fulfillment_mode_fields();
$rendered = ob_get_clean();

assert_true($rendered === '', 'virtual-only carts should not render Cart Titan fulfillment controls');

$ct_test_wc->cart = new CT_Test_Shippable_Cart();
ob_start();
$checkout->render_fulfillment_mode_fields();
$rendered = ob_get_clean();

assert_true(! str_contains($rendered, 'Delivery takes up to 48 hours.'), 'delivery option should not show timing copy');
assert_true(
    substr_count($rendered, 'Ready within 48 hours. We will email you when it is ready.') === 2,
    'store and locker pickup options should show 48-hour email-ready copy'
);

$ct_test_wc->cart = new CT_Test_Cart();
$errors = new WP_Error();
$checkout->validate_checkout_before_payment([], $errors);

assert_true(! $errors->has_errors(), 'in-stock virtual-only carts should not require shipping method selection');
assert_true($client->quote_requests === 0, 'virtual-only carts should not request Cart Titan quotes');
assert_true($session->selected_option === [], 'stale Cart Titan selection should be cleared for virtual-only carts');

$ct_test_wc->cart = new CT_Test_Cart(false);
$errors = new WP_Error();
$checkout->validate_checkout_before_payment([], $errors);

assert_true($errors->has_errors(), 'stock validation should still run for virtual-only carts');
assert_true(
    str_contains(implode(' | ', $errors->get_error_messages()), 'Digital Gift Card is now out of stock'),
    'virtual-only stock errors should remain explicit'
);

echo "virtual-cart-checkout-test: ok\n";
