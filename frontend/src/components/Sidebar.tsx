import { Plus, Search, Trash2, X } from "lucide-react";
import type { SessionInfo } from "../types";

interface Props {
  sessions: SessionInfo[];
  activeId: string | null;
  open: boolean;
  onClose: () => void;
  onNew: () => void;
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
}

export function Sidebar({ sessions, activeId, open, onClose, onNew, onOpen, onDelete }: Props) {
  function confirmDelete(session: SessionInfo) {
    if (window.confirm(`Delete "${session.title}"? This can't be undone.`)) onDelete(session.id);
  }

  return (
    <>
      {open && <div className="backdrop" onClick={onClose} />}
      <aside id="sidebar" className={open ? "sidebar open" : "sidebar"}>
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <Search size={18} strokeWidth={2.6} />
          </span>
          <span>Deep Research</span>
          <button type="button" className="icon-button close" onClick={onClose} aria-label="Close menu">
            <X size={20} />
          </button>
        </div>

        <button type="button" className="new-button" onClick={onNew}>
          <Plus size={18} /> New research
        </button>

        <nav aria-label="Your research">
          <h2>Your research</h2>
          {sessions.length === 0 ? (
            <p>Questions you ask in this browser will be listed here.</p>
          ) : (
            <ul>
              {sessions.map((session) => (
                <li key={session.id} className={session.id === activeId ? "active" : undefined}>
                  <button
                    type="button"
                    className="session"
                    title={session.title}
                    aria-current={session.id === activeId ? "page" : undefined}
                    onClick={() => onOpen(session.id)}
                  >
                    {session.title}
                  </button>
                  <button
                    type="button"
                    className="icon-button"
                    onClick={() => confirmDelete(session)}
                    aria-label={`Delete ${session.title}`}
                  >
                    <Trash2 size={16} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </nav>
      </aside>
    </>
  );
}
