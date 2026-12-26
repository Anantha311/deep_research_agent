import { RotateCcw } from "lucide-react";
import { memo } from "react";
import { withSourceList } from "../lib/citations";
import type { Source, Turn } from "../types";
import { Answer } from "./Answer";
import { CopyButton } from "./CopyButton";
import { ProgressSteps } from "./ProgressSteps";

function Sources({ sources }: { sources: Source[] }) {
  return (
    <section className="sources" aria-label="Sources">
      <h3>Sources</h3>
      <ol>
        {sources.map((source, index) => (
          <li key={source.url}>
            <a href={source.url} target="_blank" rel="noreferrer" title={source.url}>
              <span className="source-number">{index + 1}</span>
              <span className="source-text">
                <strong>{source.title}</strong>
                <span>{source.domain}</span>
              </span>
            </a>
          </li>
        ))}
      </ol>
    </section>
  );
}

export const TurnView = memo(function TurnView({ turn, onRetry }: { turn: Turn; onRetry: (turn: Turn) => void }) {
  const running = turn.status === "running";
  const unfinished = turn.status === "failed" || turn.status === "stopped";

  return (
    <article className="turn">
      <h2 className="question">{turn.query}</h2>
      {running && !turn.answer && turn.progress && <ProgressSteps progress={turn.progress} />}
      {turn.answer && <Answer text={turn.answer} sources={turn.sources} streaming={running} />}
      {unfinished && (
        <div className={turn.status === "failed" ? "outcome failed" : "outcome"} role="alert">
          <p>{turn.error ?? "You stopped this research, so it wasn't saved."}</p>
          <button type="button" className="text-button" onClick={() => onRetry(turn)}>
            <RotateCcw size={16} /> Try again
          </button>
        </div>
      )}
      {turn.sources.length > 0 && <Sources sources={turn.sources} />}
      {turn.status === "done" && <CopyButton text={withSourceList(turn.answer, turn.sources)} />}
    </article>
  );
});
