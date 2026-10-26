<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Gift_Card_Fees
{
    private array $product_credit = [];

    public function register(): void
    {
        add_action('woocommerce_cart_calculate_fees', [$this, 'adjust_transaction_fee'], 20);
        add_action('woocommerce_checkout_create_order', [$this, 'record_shipping_credit'], 15);
    }

    public function adjust_transaction_fee($cart): void
    {
        $this->product_credit = [];
        if (! function_exists('YITH_YWGC')) {
            return;
        }

        $has_gift_card = false;
        $unused_credit = 0.0;
        foreach ($cart->get_coupons() as $coupon) {
            $code = $coupon->get_code();
            $gift = YITH_YWGC()->get_gift_card_by_code($code);
            if (! is_object($gift) || ! $gift->exists()) {
                continue;
            }
            $has_gift_card = true;
            $this->product_credit[$code] = (float) $cart->get_coupon_discount_amount($code, false);
            // Product discounts have already been applied. YITH applies any
            // remaining credit to shipping after Woo calculates these fees.
            $unused_credit += max(0.0, (float) $coupon->get_amount()
                - $this->product_credit[$code]);
        }
        if (! $has_gift_card) {
            return;
        }

        $fees = $cart->fees_api()->get_fees();
        if (! isset($fees['transaction-fees']) || $fees['transaction-fees']->name !== 'Transaction fees') {
            return;
        }

        $cash_remainder = round(max(0.0, (float) $cart->get_cart_contents_total()
            + (float) $cart->get_shipping_total() - $unused_credit), wc_get_price_decimals());
        if ($cash_remainder <= 0) {
            unset($fees['transaction-fees']);
        } else {
            // Preserve the approved customer surcharge and existing tax flags.
            $fees['transaction-fees']->amount = round($cash_remainder * 0.015 + 100, wc_get_price_decimals());
        }
        $cart->fees_api()->set_fees($fees);
    }

    public function record_shipping_credit(WC_Order $order): void
    {
        $credit = 0.0;
        foreach ($order->get_items('coupon') as $coupon) {
            $code = $coupon->get_code();
            if (array_key_exists($code, $this->product_credit)) {
                $credit += max(0.0, (float) $coupon->get_discount()
                    + (float) $coupon->get_discount_tax() - $this->product_credit[$code]);
            }
        }
        $credit = round($credit, wc_get_price_decimals());
        if ($credit > (float) $order->get_shipping_total()) {
            // Do not mislabel credit applied to some other charge as delivery.
            throw new Exception(__('Gift-card credit could not be reconciled with delivery. Please review your checkout before paying.', 'cart-titan-woo-plugin'));
        }
        $order->update_meta_data('_ct_gift_card_shipping_credit_amount', $credit);
    }

}
