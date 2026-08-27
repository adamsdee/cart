<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Session
{
    private const SESSION_QUOTES = 'ct_quote_response';
    private const SESSION_SELECTED = 'ct_selected_option';
    private const SESSION_INTENT = 'ct_fulfillment_intent';
    private const SESSION_QUOTE_FINGERPRINT = 'ct_quote_request_fingerprint';
    private const SESSION_DELIVERY_AREA_CODE = 'ct_delivery_area_code';

    public function set_quote_response(array $quote_response): void
    {
        if (WC()->session) {
            WC()->session->set(self::SESSION_QUOTES, $quote_response);
        }
    }

    public function get_quote_response(): array
    {
        if (! WC()->session) {
            return [];
        }

        $value = WC()->session->get(self::SESSION_QUOTES);

        return is_array($value) ? $value : [];
    }

    public function set_quote_request_fingerprint(string $fingerprint): void
    {
        if (WC()->session) {
            WC()->session->set(self::SESSION_QUOTE_FINGERPRINT, $fingerprint);
        }
    }

    public function get_quote_request_fingerprint(): ?string
    {
        if (! WC()->session) {
            return null;
        }

        $value = WC()->session->get(self::SESSION_QUOTE_FINGERPRINT);

        return is_string($value) && $value !== '' ? $value : null;
    }

    public function set_selected_option(array $selected): void
    {
        if (WC()->session) {
            WC()->session->set(self::SESSION_SELECTED, $selected);
        }
    }

    public function get_selected_option(): array
    {
        if (! WC()->session) {
            return [];
        }

        $value = WC()->session->get(self::SESSION_SELECTED);

        return is_array($value) ? $value : [];
    }

    public function set_fulfillment_intent(array $intent): void
    {
        if (WC()->session) {
            WC()->session->set(self::SESSION_INTENT, $intent);
        }
    }

    public function get_fulfillment_intent(): array
    {
        if (! WC()->session) {
            return $this->default_fulfillment_intent();
        }

        $value = WC()->session->get(self::SESSION_INTENT);

        return is_array($value) ? array_merge($this->default_fulfillment_intent(), $value) : $this->default_fulfillment_intent();
    }

    public function clear(): void
    {
        if (! WC()->session) {
            return;
        }

        WC()->session->set(self::SESSION_QUOTES, null);
        WC()->session->set(self::SESSION_SELECTED, null);
        WC()->session->set(self::SESSION_INTENT, null);
        WC()->session->set(self::SESSION_QUOTE_FINGERPRINT, null);
        WC()->session->set(self::SESSION_DELIVERY_AREA_CODE, null);
    }

    public function set_delivery_area_code(?string $delivery_area_code): void
    {
        if (WC()->session) {
            WC()->session->set(self::SESSION_DELIVERY_AREA_CODE, $delivery_area_code ?: null);
        }
    }

    public function get_delivery_area_code(): ?string
    {
        if (! WC()->session) {
            return null;
        }

        $value = WC()->session->get(self::SESSION_DELIVERY_AREA_CODE);

        return is_string($value) && $value !== '' ? $value : null;
    }

    private function default_fulfillment_intent(): array
    {
        return [
            'mode' => 'delivery',
            'pickup_location_code' => null,
            'locker_location_code' => null,
        ];
    }
}
