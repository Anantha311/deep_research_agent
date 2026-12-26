import { useMemo } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { linkCitations, trimPartialCitation } from "../lib/citations";
import type { Source } from "../types";

interface Props {
  text: string;
  sources: Source[];
  streaming: boolean;
}

const PLUGINS = [remarkGfm];

export function Answer({ text, sources, streaming }: Props) {
  const components = useMemo<Components>(
    () => ({
      a: ({ href, children }) => {
        const number = Number(/^#source-(\d+)$/.exec(href ?? "")?.[1]);
        const source = sources[number - 1];
        return source ? (
          <a
            className="citation"
            href={source.url}
            target="_blank"
            rel="noreferrer"
            title={`${source.title} (${source.domain})`}
            aria-label={`Source ${number}: ${source.title}`}
          >
            {children}
          </a>
        ) : (
          <a href={href} target="_blank" rel="noreferrer">
            {children}
          </a>
        );
      },
      table: ({ children }) => (
        <div className="table-scroll">
          <table>{children}</table>
        </div>
      ),
    }),
    [sources],
  );

  const markdown = linkCitations(streaming ? trimPartialCitation(text) : text, sources.length);
  return (
    <div className={streaming ? "answer streaming" : "answer"}>
      <Markdown remarkPlugins={PLUGINS} components={components}>
        {markdown}
      </Markdown>
    </div>
  );
}
