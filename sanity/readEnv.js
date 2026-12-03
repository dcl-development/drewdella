/** @typedef {{ projectId: string, dataset: string, apiVersion: string }} SanityPublicEnv */

export const SANITY_API_VERSION_DEFAULT = "2025-08-06";

/**
 * @param {string | undefined} value
 * @param {string} name — used only in the error message (must match the real env var name)
 * @returns {string}
 */
function requiredPublicEnv(value, name) {
  const trimmed = value?.trim();
  if (!trimmed) {
    throw new Error(`Missing required environment variable: ${name}`);
  }
  return trimmed;
}

/** @returns {SanityPublicEnv} */
export function getSanityPublicEnv() {
  return {
    projectId: requiredPublicEnv(
      process.env.NEXT_PUBLIC_SANITY_PROJECT_ID,
      "NEXT_PUBLIC_SANITY_PROJECT_ID",
    ),
    dataset: requiredPublicEnv(
      process.env.NEXT_PUBLIC_SANITY_DATASET,
      "NEXT_PUBLIC_SANITY_DATASET",
    ),
    apiVersion:
      process.env.NEXT_PUBLIC_SANITY_API_VERSION?.trim() ||
      SANITY_API_VERSION_DEFAULT,
  };
}