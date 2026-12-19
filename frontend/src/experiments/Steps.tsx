// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Where the current experiment is in the workflow. Results are shown as in
// development until the Simulation Arena exists.

export type Stage = "question" | "design" | "check" | "locked";

const STAGES: { id: Stage | "results"; label: string }[] = [
  { id: "question", label: "Question" },
  { id: "design", label: "Design" },
  { id: "check", label: "Check the positions" },
  { id: "locked", label: "Lock" },
  { id: "results", label: "Results" },
];

export function Steps({ current }: { current: Stage }) {
  const at = STAGES.findIndex((s) => s.id === current);
  return (
    <ol className="stepper" aria-label="Experiment progress">
      {STAGES.map((stage, index) => {
        const state =
          stage.id === "results" ? "later" : index < at || (current === "locked" && index === at) ? "done" : index === at ? "current" : "upcoming";
        return (
          <li key={stage.id} className={`stepper__item stepper__item--${state}`} aria-current={state === "current" ? "step" : undefined}>
            <span className="stepper__label">{stage.label}</span>
            {stage.id === "results" ? <span className="stepper__note">in development</span> : null}
          </li>
        );
      })}
    </ol>
  );
}
