import LyricsPage from "@/views/LyricsPage/LyricsPage.jsx";
import SerpMessage from "@/components/SerpMessage/SerpMessage.jsx";
import { getLyricsList } from "@/lib/content";
import { skipSanityFailureCache } from "@/lib/sanityCache";
import { pageMetadataAsync } from "@/lib/seo";

export const revalidate = 3600;

export async function generateMetadata() {
  return pageMetadataAsync({
    title: "Lyrics",
    description: "Lyrics by Drew Della.",
    path: "/lyrics",
  });
}

export default async function Page() {
  try {
    const songs = await getLyricsList();
    return <LyricsPage initialSongs={songs || []} />;
  } catch (error) {
    skipSanityFailureCache();
    console.error("Lyrics list error:", error);
    return (
      <SerpMessage
        title="Lyrics are taking a break."
        detail="Couldn’t load lyrics right now. Try again in a bit."
        links={[
          { to: "/music", label: "Music" },
          { to: "/", label: "All results" },
        ]}
      />
    );
  }
}
