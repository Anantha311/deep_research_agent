const EXAMPLES = [
  "Compare the economies of India and Germany",
  "Is coffee good or bad for your health?",
  "What caused the 2022 inflation spike in the US?",
  "How close are we to practical quantum computers?",
];

export function Welcome({ onAsk }: { onAsk: (query: string) => void }) {
  return (
    <div className="examples">
      {EXAMPLES.map((example) => (
        <button key={example} type="button" onClick={() => onAsk(example)}>
          {example}
        </button>
      ))}
    </div>
  );
}
