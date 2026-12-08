// Anonymous device ID, created once per browser and sent with price submissions.
// It lets the server count "different people" (so one person can't fake a
// verified price by submitting 3 times) without knowing who anyone is: it's a
// random string, and the server only stores a salted hash of it.

const KEY = "naijaprice_device_id";
let memoryFallback: string | null = null;

function randomId(): string {
  // randomUUID only exists on secure (https / localhost) pages; getRandomValues works everywhere.
  const c: Crypto = globalThis.crypto;
  if (typeof c.randomUUID === "function") {
    return c.randomUUID().replace(/-/g, "");
  }
  const bytes = new Uint8Array(16);
  c.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function getDeviceId(): string {
  try {
    let id = localStorage.getItem(KEY);
    if (!id) {
      id = randomId();
      localStorage.setItem(KEY, id);
    }
    return id;
  } catch {
    // Private browsing / storage blocked: keep one ID for this page session.
    if (!memoryFallback) memoryFallback = randomId();
    return memoryFallback;
  }
}
