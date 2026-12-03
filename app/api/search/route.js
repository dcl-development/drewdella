import { buildSearchIndex } from "@/lib/searchIndex";
import { skipSanityFailureCache } from "@/lib/sanityCache";

export const revalidate = 3600;

export async function GET() {
  try {
    const docs = await buildSearchIndex();
    return Response.json(docs);
  } catch (error) {
    skipSanityFailureCache();
    console.error("Search index error:", error);
    return Response.json(
      { error: "Failed to load search" },
      { status: 500, headers: { "Cache-Control": "no-store" } }
    );
  }
}
