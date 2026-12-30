import EditorClient from "@/components/Editor/EditorClient";
import { editorPasswordConfigured, requireEditorSession } from "@/lib/editor/auth.js";

export const metadata = {
  title: "Music video editor",
  robots: { index: false, follow: false },
};

export default async function EditorPage() {
  const configured =
    editorPasswordConfigured() && Boolean(process.env.EDITOR_DATABASE_URL?.trim());
  const session = configured ? await requireEditorSession() : null;

  return (
    <EditorClient configured={configured} initialAuthed={Boolean(session)} />
  );
}