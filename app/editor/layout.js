import { editorPasswordConfigured } from "@/lib/editor/auth.js";

export const metadata = {
  title: "Music video editor",
  robots: { index: false, follow: false },
};

export default function EditorLayout({ children }) {
  return (
    <div className="editor-root" data-editor-configured={editorPasswordConfigured()}>
      {children}
    </div>
  );
}