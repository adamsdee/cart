<?php

if (! defined('ABSPATH')) {
    exit;
}

/** Recover only approved locker selections, shared by ingest and the order summary. */
final class CT_Woo_Locker_Selection
{
    private const LOCATIONS = [
        'abuja_apo_ap_locker' => ['label' => 'AP Filling Station, Apo', 'id' => '2100016566'],
        'abuja_maitama_ap_locker' => ['label' => 'AP Filling Station, Maitama', 'id' => '2100016567'],
    ];

    public static function resolve($order): array
    {
        $meta = static fn (string $key): string => trim((string) $order->get_meta($key, true));
        $snapshot = json_decode($meta('_ct_quote_snapshot_json'), true);
        $option = is_array($snapshot['option'] ?? null) ? $snapshot['option'] : [];
        $codes = array_filter([
            $meta('_ct_locker_location_code'),
            trim((string) ($option['locker_location_code'] ?? '')),
        ]);
        foreach ([$meta('_ct_selected_option_code'), $option['option_code'] ?? ''] as $option_code) {
            foreach (self::LOCATIONS as $code => $location) {
                if ($option_code === 'locker_pickup.' . $code) {
                    $codes[] = $code;
                }
            }
        }
        $unresolved_label = false;
        $lekki_label = false;
        if (method_exists($order, 'get_items')) {
            foreach ((array) $order->get_items('shipping') as $item) {
                if (! is_object($item) || ! method_exists($item, 'get_method_title')) {
                    continue;
                }
                $title = strtolower(trim((string) $item->get_method_title()));
                $matched = false;
                $lekki_label = $lekki_label || $title === 'lekki smart locker';
                foreach (self::LOCATIONS as $code => $location) {
                    if ($title === strtolower($location['label'])) {
                        $codes[] = $code;
                        $matched = true;
                    }
                }
                if (! $matched && (str_contains($title, 'ap filling station') || (str_contains($title, 'locker') && ! str_contains($title, 'lekki')))) {
                    $unresolved_label = true;
                }
            }
        }
        $codes = array_values(array_unique($codes));
        $code = $codes[0] ?? '';
        $issue = null;
        if ($code === '' && ! $lekki_label && ($meta('_ct_fulfillment_mode') === 'locker_pickup' || $meta('_ct_service_level_code') === 'locker')) {
            $issue = 'Locker location is missing; review the shipping selection.';
        }
        if (count($codes) > 1) {
            $issue = 'Conflicting saved locker selections; review the shipping selection.';
        } elseif ($code !== '' && ! isset(self::LOCATIONS[$code]) && $code !== 'lekki_smart_locker') {
            $issue = 'Unknown locker selection; review the shipping selection.';
        } elseif ($code === '' && $unresolved_label) {
            $issue = 'Locker shipping label is not an approved location; review the shipping selection.';
        }
        if (isset(self::LOCATIONS[$code])) {
            foreach ([$meta('_ct_provider_hint'), $option['provider_hint'] ?? ''] as $provider) {
                if ($provider !== '' && $provider !== 'fez') {
                    $issue = 'Saved provider conflicts with the FEZ locker selection.';
                }
            }
            foreach ([$meta('_ct_fulfillment_mode'), $option['mode'] ?? ''] as $mode) {
                if ($mode !== '' && $mode !== 'locker_pickup') {
                    $issue = 'Saved fulfillment mode conflicts with the locker selection.';
                }
            }
            if ($meta('_ct_pickup_location_code') !== '' || ! empty($option['pickup_location_code'])) {
                $issue = 'Saved store pickup conflicts with the locker selection.';
            }
            foreach ([$meta('_ct_provider_location_id'), $option['metadata']['provider_location_id'] ?? ''] as $id) {
                if ($id !== '' && (string) $id !== self::LOCATIONS[$code]['id']) {
                    $issue = 'Saved FEZ locker ID conflicts with the locker selection.';
                }
            }
        }
        return [
            'issue' => $issue,
            'code' => isset(self::LOCATIONS[$code]) ? $code : null,
            'label' => self::LOCATIONS[$code]['label'] ?? null,
            'id' => self::LOCATIONS[$code]['id'] ?? null,
        ];
    }
}
