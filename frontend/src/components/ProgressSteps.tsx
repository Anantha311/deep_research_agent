import { Check, FileText, Filter, Globe, ListTree, PenLine, type LucideIcon } from "lucide-react";
import type { Progress, Step } from "../types";

const STEPS: { step: Step; label: string; icon: LucideIcon }[] = [
  { step: "planning", label: "Plan", icon: ListTree },
  { step: "searching", label: "Search the web", icon: Globe },
  { step: "fetching", label: "Read pages", icon: FileText },
  { step: "selecting", label: "Select sources", icon: Filter },
  { step: "answering", label: "Write answer", icon: PenLine },
];

export function ProgressSteps({ progress }: { progress: Progress }) {
  const position = STEPS.findIndex(({ step }) => step === progress.step);
  return (
    <div className="progress">
      <ol>
        {STEPS.map(({ step, label, icon: Icon }, index) => (
          <li key={step} className={index < position ? "complete" : index === position ? "current" : undefined}>
            <span className="step-icon" aria-hidden="true">
              {index < position ? <Check size={16} strokeWidth={3} /> : <Icon size={16} />}
            </span>
            <span>{label}</span>
          </li>
        ))}
      </ol>
      <p role="status">
        <span className="visually-hidden">{STEPS[position]?.label}: </span>
        {progress.data}
      </p>
    </div>
  );
}
