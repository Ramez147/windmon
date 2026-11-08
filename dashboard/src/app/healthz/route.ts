export const dynamic = "force-dynamic";

/** Container healthcheck: independent of the backend. */
export function GET() {
  return Response.json({ status: "ok" });
}
