<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Quote_Cache
{
    public function fingerprint(array $payload): string
    {
        $normalized = $payload;
        unset($normalized['requested_at']);

        return hash('sha256', $this->encode_json($this->normalize($normalized)));
    }

    public function should_reuse(array $cached_quote, ?string $cached_fingerprint, string $requested_fingerprint, ?int $now = null): bool
    {
        if ($cached_fingerprint === null || $cached_fingerprint === '' || $cached_fingerprint !== $requested_fingerprint) {
            return false;
        }

        $expires_at = (string) ($cached_quote['expires_at'] ?? '');
        if ($expires_at === '') {
            return false;
        }

        $expires_timestamp = strtotime($expires_at);
        if ($expires_timestamp === false) {
            return false;
        }

        $current_timestamp = $now ?? time();

        return $expires_timestamp > $current_timestamp;
    }

    private function normalize(mixed $value): mixed
    {
        if (! is_array($value)) {
            return $value;
        }

        if (array_is_list($value)) {
            return array_map([$this, 'normalize'], $value);
        }

        ksort($value);
        foreach ($value as $key => $item) {
            $value[$key] = $this->normalize($item);
        }

        return $value;
    }

    private function encode_json(mixed $value): string
    {
        if (function_exists('wp_json_encode')) {
            return (string) wp_json_encode($value);
        }

        return (string) json_encode($value, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    }
}
