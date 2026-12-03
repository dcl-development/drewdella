/**
 * Vercel cron sends `Authorization: Bearer <CRON_SECRET>`.
 * @param {Request} request
 * @returns {{ authorized: true } | { authorized: false, status: 401 | 500, error: string }}
 */
export function authorizeCron(request) {
  const secret = process.env.CRON_SECRET?.trim();
  if (!secret) {
    return {
      authorized: false,
      status: 500,
      error: "CRON_SECRET is not configured",
    };
  }
  const header = request.headers.get("authorization") || "";
  if (header !== `Bearer ${secret}`) {
    return { authorized: false, status: 401, error: "Unauthorized" };
  }
  return { authorized: true };
}