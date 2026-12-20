// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// A locked experiment: its permanent record, evaluation and evidence (local lab),
// stored units, verification and versions.

import { useCallback, useEffect, useState } from "react";

import { api } from "../services/api";
import type { Experiment, Job, StoredPosition } from "../types/api";
import { groupByUnit } from "./logic";
import { RunPanel } from "./RunPanel";
import { SpecSummary } from "./SpecSummary";
import { UnitArms } from "./UnitArms";
import { useJobWatch } from "./useJobWatch";

const PAGE = 30; // ten units of three arms

function StoredUnits({ experiment }: { experiment: Experiment }) {
  const [rows, setRows] = useState<StoredPosition[]>([]);
  const [next, setNext] = useState<number | null>(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(
    (after: number, replace: boolean) => {
      setLoading(true);
      api
        .experimentPositions(experiment.id, after, PAGE)
        .then((page) => {
          setRows((r) => (replace ? page.rows : [...r, ...page.rows]));
          setNext(page.next_after);
        })
        .catch((err: unknown) => setError((err as Error).message))
        .finally(() => setLoading(false));
    },
    [experiment.id],
  );
  useEffect(() => load(0, true), [load]);

  const order = experiment.spec?.arms.map((a) => a.id) ?? [];
  const units = groupByUnit(rows);
  return (
    <div className="card">
      <div className="card__head">
        <h2 className="card__title">Stored units</h2>
        <span className="small muted mono">{experiment.unit_count.toLocaleString()} units</span>
      </div>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      {units.map(([pairId, arms]) => {
        const first = arms[order[0] ?? ""] ?? Object.values(arms)[0];
        const owner = first?.features.owner === "b" ? "Black" : "White";
        return (
          <UnitArms
            key={pairId}
            unitId={pairId}
            order={order}
            arms={Object.fromEntries(
              Object.entries(arms).map(([arm, row]) => [
                arm,
                { fen: row.fen, changed: (row.features.changed ?? {}) as Record<string, string> },
              ]),
            )}
            meta={`${owner} owns the pieces · ${first?.group_id ?? ""}`}
          />
        );
      })}
      {next !== null ? (
        <button type="button" className="button" disabled={loading} onClick={() => load(next, false)}>
          {loading ? "Loading…" : "Load more"}
        </button>
      ) : null}
    </div>
  );
}

function VerifyCard({ experiment, canRun }: { experiment: Experiment; canRun: boolean }) {
  const [jobId, setJobId] = useState<string | null>(null);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const done = useCallback((job: Job) => {
    setJobId(null);
    if (job.status === "completed") setResult(job.result);
    else setError(job.status_reason ?? `The verification job ended as ${job.status}.`);
  }, []);
  const job = useJobWatch(jobId, done);
  return (
    <div className="card">
      <h2 className="card__title">Verify</h2>
      <p className="muted small">
        Redraws every unit from the stored spec and the datasets, and compares the spec hash and every stored
        position. A match shows the experiment is reproducible on this server.
      </p>
      {canRun ? (
        <button
          type="button"
          className="button"
          disabled={jobId !== null}
          onClick={() => {
            setError(null);
            setResult(null);
            api
              .verifyExperiment(experiment.id)
              .then((res) => setJobId(res.job_id))
              .catch((err: unknown) => setError((err as Error).message));
          }}
        >
          {jobId ? `Verifying… ${job?.progress_percent ?? 0}%` : "Verify now"}
        </button>
      ) : (
        <p className="muted small">Sign in to run a verification.</p>
      )}
      {result ? (
        <div className={`notice${result.verified ? "" : " notice--error"}`} role="status">
          <p>
            {result.verified
              ? `Verified: the spec hash and all ${String(result.units_stored)} stored units match a fresh draw.`
              : `Not verified. Hash matches: ${String(result.hash_matches)}; positions match: ${String(result.positions_match)}.`}
          </p>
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

function History({ experiment, onOpen }: { experiment: Experiment; onOpen: (id: string) => void }) {
  const [versions, setVersions] = useState<Experiment[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    api
      .experimentHistory(experiment.id, controller.signal)
      .then(setVersions)
      .catch(() => undefined);
    return () => controller.abort();
  }, [experiment.id, experiment.updated_at]);
  if (versions.length < 2) return null;
  return (
    <div className="card">
      <h2 className="card__title">Versions</h2>
      <ul className="plain small">
        {versions.map((v) => (
          <li key={v.id}>
            <button type="button" className="link-button mono" onClick={() => onOpen(v.id)}>
              {v.id}
            </button>{" "}
            <span className={`badge badge--${v.status}`}>{v.status}</span>
            {v.parent_version_id ? <span className="muted"> from {v.parent_version_id}</span> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function LockedView({
  experiment,
  canModify,
  canRun,
  localLab = false,
  onOpen,
}: {
  experiment: Experiment;
  canModify: boolean;
  canRun: boolean;
  /** Runs and analyses use the local engine, so they exist only in the local lab. */
  localLab?: boolean;
  onOpen: (id: string) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const report = experiment.lock_report;
  return (
    <>
      <SpecSummary experiment={experiment} />
      {report ? (
        <div className="card">
          <h2 className="card__title">Lock report</h2>
          <dl className="facts">
            <dt>Locked</dt>
            <dd className="mono">{experiment.locked_at}</dd>
            <dt>Units</dt>
            <dd className="mono">
              {report.units_drawn.toLocaleString()} of {report.units_requested.toLocaleString()} requested
              {report.exhausted_population ? " (every eligible position was used)" : ""}
            </dd>
            <dt>Eligible</dt>
            <dd className="mono">{(report.counts.eligible ?? 0).toLocaleString()}</dd>
            <dt>Rejected</dt>
            <dd className="mono small">
              {Object.entries(report.rejected)
                .map(([k, n]) => `${k}: ${n}`)
                .join(", ") || "none"}
            </dd>
            <dt>Evaluator</dt>
            <dd className="mono">
              {report.evaluator.engine} · {report.evaluator.profile}
            </dd>
          </dl>
          {localLab ? null : (
            <p className="muted small">
              Engine evaluation runs in the local research lab; its results appear here once they are published.
            </p>
          )}
        </div>
      ) : null}
      {localLab ? <RunPanel experiment={experiment} /> : null}
      <VerifyCard experiment={experiment} canRun={canRun} />
      {canModify ? (
        <div className="card">
          <h2 className="card__title">New version</h2>
          <p className="muted small">
            Starts a draft copy of this spec. The locked version and its positions stay exactly as they are.
          </p>
          <button
            type="button"
            className="button"
            onClick={() => {
              setError(null);
              api
                .newExperimentVersion(experiment.id)
                .then((res) => onOpen(res.experiment.id))
                .catch((err: unknown) => setError((err as Error).message));
            }}
          >
            Create new version
          </button>
          {error ? (
            <p className="error-text" role="alert">
              {error}
            </p>
          ) : null}
        </div>
      ) : null}
      <History experiment={experiment} onOpen={onOpen} />
      <StoredUnits experiment={experiment} />
    </>
  );
}
