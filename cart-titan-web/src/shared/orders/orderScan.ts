const cartId = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Keyboard scanners type the existing protected QR URL into the focused input.
// Extract only a Cart order identity; never follow a scanned external URL.
export const orderIdFromScan = (value: string): string | null => {
  const input = value.trim();
  if (cartId.test(input)) return input.toLowerCase();
  try {
    const url = new URL(input, window.location.origin);
    if (url.origin !== window.location.origin) return null;
    if (url.username || url.password || url.search || url.hash) return null;
    const match = /^\/orders\/([^/]+)\/?$/.exec(url.pathname);
    return match && cartId.test(match[1]) ? match[1].toLowerCase() : null;
  } catch {
    return null;
  }
};
