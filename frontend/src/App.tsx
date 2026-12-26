import { Menu } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Composer } from "./components/Composer";
import { Sidebar } from "./components/Sidebar";
import { TurnView } from "./components/TurnView";
import { Welcome } from "./components/Welcome";
import { useResearch } from "./hooks/useResearch";

export default function App() {
  const research = useResearch();
  const { turns, loading, notice, running, ask } = research;
  const [menuOpen, setMenuOpen] = useState(false);
  const conversation = useRef<HTMLDivElement>(null);
  const isEmpty = turns.length === 0 && !loading;
  const lastTurnId = turns.at(-1)?.id;

  // Bring the newest question to the top. The page then stays put while the answer arrives.
  useEffect(() => {
    if (lastTurnId !== undefined) conversation.current?.lastElementChild?.scrollIntoView({ block: "start" });
  }, [lastTurnId]);

  useEffect(() => {
    if (!menuOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && setMenuOpen(false);
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [menuOpen]);

  return (
    <div className="layout">
      <Sidebar
        sessions={research.sessions}
        activeId={research.activeId}
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        onNew={() => {
          research.reset();
          setMenuOpen(false);
        }}
        onOpen={(id) => {
          void research.openSession(id);
          setMenuOpen(false);
        }}
        onDelete={(id) => void research.removeSession(id)}
      />
      <main className={isEmpty ? "empty" : undefined}>
        <header className="topbar">
          <button
            type="button"
            className="icon-button"
            onClick={() => setMenuOpen(true)}
            aria-label="Open menu"
            aria-controls="sidebar"
            aria-expanded={menuOpen}
          >
            <Menu size={22} />
          </button>
          <span>Deep Research</span>
        </header>

        {notice && (
          <p className="notice" role="alert">
            {notice}
          </p>
        )}
        {isEmpty && (
          <div className="hero">
            <h1>
              What do you want to <em>understand</em>?
            </h1>
            <p>Ask a question. Get an answer researched on the live web, with every source linked.</p>
          </div>
        )}
        {loading && (
          <p className="loading" role="status">
            Loading your research…
          </p>
        )}
        <div className="conversation" ref={conversation}>
          {turns.map((turn) => (
            <TurnView key={turn.id} turn={turn} onRetry={research.retry} />
          ))}
        </div>
        <Composer
          placeholder={isEmpty ? "Ask a research question" : "Ask a follow-up question"}
          running={running}
          disabled={loading}
          onAsk={ask}
          onStop={research.stop}
        />
        {isEmpty && <Welcome onAsk={ask} />}
      </main>
    </div>
  );
}
