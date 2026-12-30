import type { Step } from "./api";
import { time } from "./format";

const KIND_LABELS: Record<Step["kind"], string> = {
  tool_call: "Tool call",
  tool_result: "Result",
  reply: "Reply",
  error: "Stopped",
};

function StepText({ step }: Readonly<{ step: Step }>) {
  if (step.kind !== "tool_result")
    return <p className="step-text">{step.text}</p>;
  const split = step.text.indexOf(": ");
  return (
    <details>
      <summary className="mono">{step.text.slice(0, split)}</summary>
      <pre className="step-result">{step.text.slice(split + 2)}</pre>
    </details>
  );
}

export function Steps({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel">
      <h2>Agent steps</h2>
      {steps.length === 0 ? (
        <p className="muted">The agent hasn't started on this claim.</p>
      ) : (
        <ol className="steps" aria-label="Agent steps">
          {steps.map((step) => (
            <li key={step.step_id} className={`step step-${step.kind}`}>
              <span className="step-kind">{KIND_LABELS[step.kind]}</span>
              <span className="step-time mono">{time(step.created_at)}</span>
              <StepText step={step} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
