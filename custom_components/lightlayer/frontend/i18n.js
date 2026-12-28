/* Shared localization for the administration panel and the household card.
 * English source messages are stable catalog keys. Values are display-only;
 * neither HA entity IDs nor user-configured names pass through this lookup.
 */
const VERSION = '1.1.0rc11';
const EMPTY = Object.freeze(Object.create(null));
const cache = new Map();
const tokens = /\{(\d+)\}/g;
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const placeholders = value => [...String(value).matchAll(tokens)].map(m=>m[1]).sort().join(',');

function languageOf(hass) {
  const code = String(hass?.locale?.language || hass?.language || 'en').toLowerCase().replaceAll('_','-');
  // The language preference is an identifier, never a URL or arbitrary path.
  return /^[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}$/.test(code) ? code : 'en';
}
async function readCatalog(code) {
  if (code === 'en') return EMPTY;
  if (!cache.has(code)) cache.set(code, (async () => {
    try {
      const response = await fetch(`/lightlayer_frontend/locales/${code}.json?v=${VERSION}`, {credentials:'same-origin'});
      if (!response.ok) return EMPTY;
      const values = await response.json();
      if (!values || typeof values !== 'object' || Array.isArray(values)) return EMPTY;
      const messages = Object.create(null);
      for (const [source, value] of Object.entries(values)) {
        // Catalogs are packaged code assets. Reject HTML and mismatched interpolation
        // parameters even if a contributed file has not passed CI validation.
        if (typeof value === 'string' && value !== source && value.trim() && !/[<>]/.test(value) && placeholders(source) === placeholders(value)) messages[source] = value;
      }
      return Object.freeze(messages);
    } catch { return EMPTY; }
  })());
  return cache.get(code);
}

export class LightLayerLocale {
  constructor() { this.requested = 'en'; this.language = 'en'; this.messages = EMPTY; }
  update(hass, changed) {
    const code = languageOf(hass);
    if (code === this.requested) return;
    this.requested = code;
    if (code === 'en') { this.language = 'en'; this.messages = EMPTY; changed(); return; }
    void (async () => {
      const base = code.split('-')[0];
      const baseMessages = await readCatalog(base);
      const regional = code === base ? EMPTY : await readCatalog(code);
      if (this.requested !== code) return; // a newer language selection won
      this.messages = Object.assign(Object.create(null), baseMessages, regional);
      this.language = Object.keys(this.messages).length ? code : 'en';
      changed();
    })();
  }
  text(source, args = {}) {
    const pattern = Object.hasOwn(this.messages,source) ? this.messages[source] : source;
    return String(pattern).replace(tokens, (token, key) => Object.hasOwn(args,key) ? String(args[key]) : token);
  }
  html(source, args = {}) {
    // Static catalog text is escaped. The HTML template supplies already-escaped
    // values or deliberately built markup; those arguments are not escaped twice.
    const translated = Object.hasOwn(this.messages,source);
    const pattern = translated ? escapeHTML(this.messages[source]) : source;
    return String(pattern).replace(tokens, (token,key) => Object.hasOwn(args,key) ? String(args[key]) : token);
  }
}
