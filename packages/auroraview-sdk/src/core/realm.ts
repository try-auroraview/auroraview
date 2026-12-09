/** Share SDK state across package formats, including older embedded browsers. */
export function getRealm(): typeof globalThis {
  return typeof globalThis === 'undefined' ? window : globalThis;
}
