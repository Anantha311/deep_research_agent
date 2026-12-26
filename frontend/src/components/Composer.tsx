import { ArrowUp, Square } from "lucide-react";
import { useState, type FormEvent, type KeyboardEvent } from "react";

interface Props {
  placeholder: string;
  running: boolean;
  disabled: boolean;
  onAsk: (query: string) => void;
  onStop: () => void;
}

export function Composer({ placeholder, running, disabled, onAsk, onStop }: Props) {
  const [query, setQuery] = useState("");
  const canAsk = !running && !disabled && query.trim() !== "";

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!canAsk) return;
    onAsk(query.trim());
    setQuery("");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Don't submit while an input method (e.g. for Japanese) is composing text.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form className="composer" onSubmit={submit}>
      <textarea
        aria-label="Research question"
        placeholder={placeholder}
        rows={1}
        maxLength={2000}
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        onKeyDown={handleKeyDown}
      />
      {running ? (
        <button key="stop" type="button" className="send" onClick={onStop} aria-label="Stop research">
          <Square size={16} fill="currentColor" />
        </button>
      ) : (
        <button key="send" type="submit" className="send" disabled={!canAsk} aria-label="Start research">
          <ArrowUp size={20} strokeWidth={2.6} />
        </button>
      )}
    </form>
  );
}
