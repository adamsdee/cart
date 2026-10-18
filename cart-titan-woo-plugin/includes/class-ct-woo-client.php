<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Client
{
    private CT_Woo_Settings $settings;

    public function __construct(CT_Woo_Settings $settings)
    {
        $this->settings = $settings;
    }

    public function request_quote(array $payload): array
    {
        $response = wp_remote_post(
            trailingslashit($this->settings->get('api_base_url')) . 'api/v1/storefront/woo/quotes',
            [
                'timeout' => max(1, (int) $this->settings->get('request_timeout')),
                'headers' => [
                    'Authorization' => 'Bearer ' . $this->settings->get('storefront_secret'),
                    'Content-Type' => 'application/json',
                ],
                'body' => wp_json_encode($payload),
            ]
        );

        if (is_wp_error($response)) {
            throw new RuntimeException($response->get_error_message());
        }

        $status_code = (int) wp_remote_retrieve_response_code($response);
        $body = json_decode((string) wp_remote_retrieve_body($response), true);
        if ($status_code >= 400) {
            $message = is_array($body) ? wp_json_encode($body) : 'Cart Titan quote request failed.';
            throw new RuntimeException($message ?: 'Cart Titan quote request failed.');
        }

        return is_array($body) ? $body : [];
    }

    public function request_serviceable_areas(string $state_code): array
    {
        $query = http_build_query(
            [
                'store_code' => $this->settings->get('store_code'),
                'channel_code' => 'woocommerce',
                'state_code' => $state_code,
            ]
        );
        $response = wp_remote_get(
            trailingslashit($this->settings->get('api_base_url')) . 'api/v1/storefront/areas?' . $query,
            [
                'timeout' => max(1, (int) $this->settings->get('request_timeout')),
                'headers' => [
                    'Authorization' => 'Bearer ' . $this->settings->get('storefront_secret'),
                    'Content-Type' => 'application/json',
                ],
            ]
        );

        if (is_wp_error($response)) {
            throw new RuntimeException($response->get_error_message());
        }

        $status_code = (int) wp_remote_retrieve_response_code($response);
        $body = json_decode((string) wp_remote_retrieve_body($response), true);
        if ($status_code >= 400) {
            $message = is_array($body) ? wp_json_encode($body) : 'Cart Titan areas request failed.';
            throw new RuntimeException($message ?: 'Cart Titan areas request failed.');
        }

        return is_array($body) ? $body : [];
    }

    public function ingest_order(array $payload): array
    {
        $response = wp_remote_post(
            trailingslashit($this->settings->get('api_base_url')) . 'ingest/ymir/orders',
            [
                'timeout' => max(1, (int) $this->settings->get('request_timeout')),
                'headers' => [
                    'X-Cart-Titan-Ingest-Secret' => $this->settings->get('ingest_secret'),
                    'Content-Type' => 'application/json',
                ],
                'body' => wp_json_encode($payload),
            ]
        );

        if (is_wp_error($response)) {
            throw new RuntimeException($response->get_error_message());
        }

        $status_code = (int) wp_remote_retrieve_response_code($response);
        if ($status_code >= 400) {
            throw new RuntimeException((string) wp_remote_retrieve_body($response));
        }

        $body = json_decode((string) wp_remote_retrieve_body($response), true);

        return is_array($body) ? $body : [];
    }

    public function request_provider_submission_status(string $external_order_ref): array
    {
        $query = http_build_query(['source_system' => 'woocommerce']);
        $response = wp_remote_get(
            trailingslashit($this->settings->get('api_base_url'))
            . 'ingest/ymir/orders/'
            . rawurlencode($external_order_ref)
            . '/provider-submissions?'
            . $query,
            [
                'timeout' => max(1, (int) $this->settings->get('request_timeout')),
                'headers' => [
                    'X-Cart-Titan-Ingest-Secret' => $this->settings->get('ingest_secret'),
                    'Content-Type' => 'application/json',
                ],
            ]
        );

        if (is_wp_error($response)) {
            throw new RuntimeException($response->get_error_message());
        }

        $status_code = (int) wp_remote_retrieve_response_code($response);
        $body = json_decode((string) wp_remote_retrieve_body($response), true);
        if ($status_code >= 400) {
            $message = is_array($body) ? wp_json_encode($body) : (string) wp_remote_retrieve_body($response);
            throw new RuntimeException($message ?: 'Cart Titan provider status request failed.');
        }

        return is_array($body) ? $body : [];
    }

    public function request_consult_handoff(string $code): array
    {
        $response = wp_remote_get(
            trailingslashit($this->settings->get('consult_service_base_url'))
            . 'api/website/consult-codes/'
            . rawurlencode($code),
            [
                'timeout' => max(1, (int) $this->settings->get('request_timeout')),
                'headers' => [
                    'X-Consult-Website-Token' => $this->settings->get('consult_website_token'),
                    'Content-Type' => 'application/json',
                ],
            ]
        );

        if (is_wp_error($response)) {
            throw new RuntimeException($response->get_error_message());
        }

        $status_code = (int) wp_remote_retrieve_response_code($response);
        $body = json_decode((string) wp_remote_retrieve_body($response), true);
        if ($status_code >= 400) {
            $message = is_array($body) ? wp_json_encode($body) : (string) wp_remote_retrieve_body($response);
            throw new RuntimeException($message ?: 'Consult handoff request failed.');
        }

        return is_array($body) ? $body : [];
    }

    public function convert_consult_handoff(string $code, array $payload): array
    {
        $response = wp_remote_post(
            trailingslashit($this->settings->get('consult_service_base_url'))
            . 'api/website/consult-codes/'
            . rawurlencode($code)
            . '/convert',
            [
                'timeout' => max(1, (int) $this->settings->get('request_timeout')),
                'headers' => [
                    'X-Consult-Website-Token' => $this->settings->get('consult_website_token'),
                    'Content-Type' => 'application/json',
                ],
                'body' => wp_json_encode($payload),
            ]
        );

        if (is_wp_error($response)) {
            throw new RuntimeException($response->get_error_message());
        }

        $status_code = (int) wp_remote_retrieve_response_code($response);
        $body = json_decode((string) wp_remote_retrieve_body($response), true);
        if ($status_code >= 400) {
            $message = is_array($body) ? wp_json_encode($body) : (string) wp_remote_retrieve_body($response);
            throw new RuntimeException($message ?: 'Consult handoff conversion failed.');
        }

        return is_array($body) ? $body : [];
    }
}
