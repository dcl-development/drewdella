import { unstable_noStore as noStore } from "next/cache";

/** Opt pages and handlers out of ISR when Sanity failed or we used a fallback. */
export function skipSanityFailureCache() {
  noStore();
}

/** @template T
 *  @param {T} fallback
 *  @returns {() => T}
 */
export function catchSanity(fallback) {
  return () => {
    noStore();
    return fallback;
  };
}

/** @template T
 *  @param {(error: unknown) => T} fn
 *  @returns {(error: unknown) => T}
 */
export function catchSanityFn(fn) {
  return (error) => {
    noStore();
    return fn(error);
  };
}