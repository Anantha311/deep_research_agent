import type { Source } from "../types";

const CITATION = /\[SOURCES?\s*\d[^\]]*\]/gi;
const NUMBER = /SOURCES?\s*(\d+)|[,;]\s*(\d+)(?=\s*[,;\]])/gi;

/**
 * Turn "[SOURCE 1, SOURCE 3]" into Markdown links to "#source-1" and "#source-3",
 * which the answer view shows as citation buttons. Unknown source numbers stay as text.
 */
export function linkCitations(markdown: string, sourceCount: number): string {
  return markdown.replace(CITATION, (citation) => {
    const numbers = [...citation.matchAll(NUMBER)].map((match) => Number(match[1] ?? match[2]));
    if (numbers.length === 0 || numbers.some((n) => n < 1 || n > sourceCount)) return citation;
    return [...new Set(numbers)].map((n) => `[${n}](#source-${n})`).join(" ");
  });
}

/** Hide a citation that is still being written, so "[SOU" doesn't flash on screen. */
export function trimPartialCitation(markdown: string): string {
  return markdown.replace(/\[[^\]\n]{0,80}$/, "");
}

export function withSourceList(answer: string, sources: Source[]): string {
  if (sources.length === 0) return answer;
  const list = sources.map((source, i) => `[SOURCE ${i + 1}] ${source.title} - ${source.url}`);
  return `${answer}\n\nSources\n${list.join("\n")}`;
}
