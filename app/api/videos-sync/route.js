import {
  fetchChannelVideos,
  readStoredVideos,
  storeVideos,
  videoIdsKey,
} from "../../../lib/youtubeVideos.js";
import { authorizeCron } from "../../../lib/cronAuth.js";

export async function GET(request) {
  const auth = authorizeCron(request);
  if (!auth.authorized) {
    return Response.json(
      { error: auth.error },
      { status: auth.status, headers: { "Cache-Control": "no-store" } }
    );
  }

  try {
    const videos = await fetchChannelVideos();
    const stored = await readStoredVideos();
    const unchanged = videoIdsKey(videos) === videoIdsKey(stored.videos);

    if (unchanged && stored.videos.length > 0) {
      return Response.json({
        updated: false,
        count: stored.videos.length,
        syncedAt: stored.syncedAt,
      });
    }

    const syncedAt = await storeVideos(videos);
    return Response.json({
      updated: true,
      count: videos.length,
      syncedAt,
    });
  } catch (error) {
    console.error("Video sync error:", error);
    return Response.json({ error: "Failed to sync videos" }, { status: 500 });
  }
}
