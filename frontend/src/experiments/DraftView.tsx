// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// A draft experiment: live population counts, arm previews on boards,
// decision settings, and locking. Locking is a background job; until it
// completes the draft is unchanged.

import { useCallback, useEffect, useState } from "react";

import { api } from "../services/api";
import type { Evaluator, Experiment, Job, PopulationCount, PreviewResult } from "../types/api";
import {
  type DecisionInput,
  decisionInput,
  decisionProblems,
  lockBlocker,
  lockOutcome,
  withDecision,
} from "./logic";
import { SpecSummary } from "./SpecSummary";
import { UnitArms } from "./UnitArms";
import { useJobWatch } from "./useJobWatch";

const REJECTION_TEXT: Record<string, string> = {
  hanging_substituted_piece: "a substituted piece would hang",
  side_not_to_move_in_check: "the side not to move would be in check",
  illegal: "the position would be illegal",
  group_limit: "the per-game limit was reached",
  not_applicable: "the transform does not apply",
  no_valid_square: "no valid central square",
};

function CountCard({ count, error }: { count: PopulationCount | null; error: string | null }) {
  return (
    <div className="card">
      <h2 className="card__title">Population</h2>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      {count ? (
        <>
          <dl className="facts">
            <dt>Rows scanned</dt>
            <dd className="mono">{count.rows_scanned.toLocaleString()}</dd>
            <dt>After stored filters</dt>
            <dd className="mono">{count.after_stored_column_filters.toLocaleString()}</dd>
            <dt>Eligible positions</dt>
            <dd className="mono">{count.eligible.toLocaleString()}</dd>
            <dt>Games (groups)</dt>
            <dd className="mono">{count.groups.toLocaleString()}</dd>
            <dt>Possible units</dt>
            <dd className="mono">
              up to {count.max_units_given_group_limit.toLocaleString()} (requested{" "}
              {count.n_units_requested.toLocaleString()})
            </dd>
          </dl>
          <p className="muted small">{count.note}</p>
          {count.deferred_filters.length ? (
            <p className="muted small">
              Applied when the experiment runs (Phase 5): <span className="mono">{count.deferred_filters.join(", ")}</span>
            </p>
          ) : null}
        </>
      ) : error ? null : (
        <p className="muted small">Counting…</p>
      )}
    </div>
  );
}

function DecisionEditor({
  experiment,
  maxUnits,
  onSaved,
}: {
  experiment: Experiment;
  maxUnits: number | null;
  onSaved: (experiment: Experiment) => void;
}) {
  const spec = experiment.spec;
  const [input, setInput] = useState<DecisionInput | null>(spec ? decisionInput(spec) : null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!spec || !input) return null;
  const problems = decisionProblems(input, maxUnits);
  const field = (key: keyof DecisionInput, label: string, step: string) => (
    <div className="form-field" key={key}>
      <label className="label" htmlFor={`d-${key}`}>
        {label}
      </label>
      <input
        id={`d-${key}`}
        className="input mono"
        type="number"
        step={step}
        value={input[key]}
        onChange={(e) => setInput({ ...input, [key]: Number(e.target.value) })}
      />
    </div>
  );
  const save = () => {
    setBusy(true);
    setError(null);
    api
      .updateExperiment(experiment.id, withDecision(spec, input))
      .then(onSaved)
      .catch((err: unknown) => setError((err as Error).message))
      .finally(() => setBusy(false));
  };
  return (
    <div className="card">
      <h2 className="card__title">Decision settings</h2>
      <p className="muted small">
        Fixed before any position is evaluated. The ROPE is the region of practical equivalence: differences in
        expected score inside ±half-width count as no meaningful difference.
      </p>
      <div className="form-grid">
        {field("ropeHalfWidth", "ROPE half-width", "0.005")}
        {field("interval", "Interval", "0.01")}
        {field("nUnits", "Units", "1")}
        {field("minUnits", "Minimum units", "1")}
        {field("seed", "Seed", "1")}
        {field("maxPerGroup", "Units per game", "1")}
      </div>
      <p className="muted small">
        Subgroups: <span className="mono">{spec.decision.subgroups.join(", ") || "none"}</span> · multiple
        comparisons: <span className="mono">{spec.decision.multiple_comparisons}</span>
      </p>
      {problems.map((p) => (
        <p key={p} className="small error-text">
          {p}
        </p>
      ))}
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      <button type="button" className="button" disabled={busy || problems.length > 0} onClick={save}>
        {busy ? "Saving…" : "Save settings"}
      </button>
    </div>
  );
}

function LockCard({
  experiment,
  blocker,
  onLocked,
}: {
  experiment: Experiment;
  blocker: string | null;
  onLocked: () => void;
}) {
  const [typed, setTyped] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const finished = useCallback(
    (job: Job) => {
      const outcome = lockOutcome(job);
      setJobId(null);
      if (outcome.locked) onLocked();
      else setMessage(outcome.message ?? "The lock did not complete.");
    },
    [onLocked],
  );
  const job = useJobWatch(jobId, finished);
  const request = () => {
    setError(null);
    setMessage(null);
    api
      .lockExperiment(experiment.id, typed)
      .then((res) => setJobId(res.job_id))
      .catch((err: unknown) => setError((err as Error).message));
  };
  const pct = job?.progress_percent ?? null;
  return (
    <div className="card">
      <h2 className="card__title">Lock</h2>
      <p className="small">
        Locking draws every unit, runs the position checks and stores the spec and all positions permanently. A
        locked experiment never changes; later changes become a new version. Type{" "}
        <strong className="mono">{experiment.id}</strong> to confirm.
      </p>
      {blocker ? <p className="small muted">{blocker}</p> : null}
      {jobId ? (
        <div>
          <p className="small">
            {job?.status === "queued" ? "Waiting for the worker…" : "Drawing units…"}{" "}
            {job ? `${job.progress_done.toLocaleString()} of ${job.progress_total?.toLocaleString() ?? "?"}` : ""}
          </p>
          <div
            className="progress"
            role="progressbar"
            aria-label="Lock progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={pct ?? undefined}
          >
            <div className="progress__bar" style={{ width: `${pct ?? 0}%` }} />
          </div>
          <button
            type="button"
            className="button button--small"
            onClick={() => {
              void api.cancelJob(jobId);
            }}
          >
            Cancel
          </button>
        </div>
      ) : (
        <div className="field-row">
          <label className="sr-only" htmlFor="confirm-lock">
            Experiment ID
          </label>
          <input id="confirm-lock" className="input mono" value={typed} onChange={(e) => setTyped(e.target.value)} />
          <button
            type="button"
            className="button button--primary"
            disabled={typed !== experiment.id || blocker !== null}
            onClick={request}
          >
            Lock experiment
          </button>
        </div>
      )}
      {message ? (
        <div className="notice" role="status">
          <p>{message}</p>
        </div>
      ) : null}
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function DraftView({
  experiment,
  evaluators,
  maxUnits,
  canModify,
  onChanged,
  onRemoved,
}: {
  experiment: Experiment;
  evaluators: Evaluator[];
  maxUnits: number | null;
  canModify: boolean;
  onChanged: (experiment?: Experiment) => void;
  onRemoved: () => void;
}) {
  const [count, setCount] = useState<PopulationCount | null>(null);
  const [countError, setCountError] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [removing, setRemoving] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setCount(null);
    setCountError(null);
    setPreview(null);
    setPreviewError(null);
    api
      .experimentCount(experiment.id, controller.signal)
      .then(setCount)
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setCountError((err as Error).message);
      });
    api
      .experimentPreview(experiment.id, 4, controller.signal)
      .then(setPreview)
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setPreviewError((err as Error).message);
      });
    return () => controller.abort();
  }, [experiment.id, experiment.updated_at]);

  const profileId = experiment.spec?.evaluator.engine_profile_id;
  const evaluator = evaluators.find((e) => e.profile_id === profileId);
  const blocker = lockBlocker(experiment, count, evaluator ? evaluator.usable : null);
  const order = experiment.spec?.arms.map((a) => a.id) ?? preview?.arms ?? [];

  return (
    <>
      <SpecSummary experiment={experiment} />
      <CountCard count={count} error={countError} />
      <div className="card">
        <h2 className="card__title">Arm previews</h2>
        <p className="muted small">
          The first units in draw order. Highlighted squares differ from the original position; everything else on
          the board is identical across the arms of a unit.
        </p>
        {previewError ? (
          <p className="error-text" role="alert">
            {previewError}
          </p>
        ) : null}
        {preview?.units.length === 0 ? (
          <p className="muted small">
            No unit passed the checks among the first {preview.candidates_examined.toLocaleString()} candidates.
          </p>
        ) : null}
        {preview?.units.map((unit) => (
          <UnitArms
            key={unit.pair_id}
            unitId={unit.pair_id}
            arms={unit.arms}
            order={order}
            meta={`${unit.owner === "w" ? "White" : "Black"} owns the pieces · phase ${String(unit.features.phase)} · open ${String(unit.features.openness_index)}`}
          />
        ))}
        {preview && Object.keys(preview.rejected_so_far).length ? (
          <p className="muted small">
            Rejected so far:{" "}
            {Object.entries(preview.rejected_so_far)
              .map(([reason, n]) => `${n} because ${REJECTION_TEXT[reason] ?? reason}`)
              .join("; ")}
            .
          </p>
        ) : null}
      </div>
      {canModify ? (
        <>
          <DecisionEditor
            key={experiment.updated_at}
            experiment={experiment}
            maxUnits={maxUnits}
            onSaved={(next) => onChanged(next)}
          />
          <LockCard experiment={experiment} blocker={blocker} onLocked={() => onChanged()} />
          <div className="card">
            <h2 className="card__title">Remove draft</h2>
            <p className="small muted">
              Drafts can be removed. Type <strong className="mono">{experiment.id}</strong> to confirm.
            </p>
            <div className="field-row">
              <label className="sr-only" htmlFor="confirm-remove-draft">
                Experiment ID
              </label>
              <input
                id="confirm-remove-draft"
                className="input mono"
                value={removing}
                onChange={(e) => setRemoving(e.target.value)}
              />
              <button
                type="button"
                className="button"
                disabled={removing !== experiment.id}
                onClick={() => {
                  void api.removeExperiment(experiment.id, removing).then(onRemoved);
                }}
              >
                Remove
              </button>
            </div>
          </div>
        </>
      ) : null}
    </>
  );
}
