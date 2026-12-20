// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { Job, JobsResponse } from "../types/api";
import { isActive, isResumable, progressLabel } from "./logic";

interface Props {
  data: JobsResponse | null;
  datasetNames: Record<string, string>;
  onCancel: (id: string) => void;
  onResume: (id: string) => void;
}

/** The dataset's name, a Chess.com import's player, else the label stored with the job (engine checks), else the job type. */
export function jobLabel(job: Job, datasetName?: string): string {
  if (datasetName) return datasetName;
  if (job.type === "chesscom_import" && typeof job.payload.username === "string") {
    return `Chess.com import: ${job.payload.username}`;
  }
  return typeof job.payload.label === "string" ? job.payload.label : job.type;
}

const datasetOf = (job: Job): string | undefined =>
  typeof job.payload.dataset_id === "string" ? job.payload.dataset_id : undefined;

/** Worker state, active jobs, and stopped jobs that can be resumed. */
export function JobStrip({ data, datasetNames, onCancel, onResume }: Props) {
  if (!data) return null;
  const shown = data.jobs.filter((j) => isActive(j) || isResumable(j)).slice(0, 5);
  const waiting = !data.worker.alive && data.jobs.some((j) => j.status === "queued");
  // An empty jobs panel is noise on a first visit: show it only when there is something to watch.
  if (shown.length === 0 && !waiting) return null;
  return (
    <div className="card">
      <div className="card__head">
        <h2 className="card__title">Jobs</h2>
        <span className="small">
          Worker: {data.worker.alive ? <span className="ok">running</span> : <span className="muted">not running</span>}
        </span>
      </div>
      {waiting ? (
        <div className="notice">
          <p>
            Jobs are queued but no worker is running. Start one with <code className="mono">mythlab worker</code>, or
            run the API with <code className="mono">mythlab serve --worker</code>.
          </p>
        </div>
      ) : null}
      {shown.length === 0 ? <p className="muted small">No active or resumable jobs.</p> : null}
      <ul className="jobs">
        {shown.map((job) => {
          const id = datasetOf(job);
          const pct = job.progress_percent;
          return (
            <li key={job.id} className="job">
              <div className="job__head">
                <span className={`badge badge--${job.status}`}>{job.status}</span>
                <span className="job__name">{jobLabel(job, id ? datasetNames[id] : undefined)}</span>
                {isActive(job) ? (
                  <button
                    type="button"
                    className="button button--small"
                    disabled={job.cancel_requested}
                    onClick={() => onCancel(job.id)}
                  >
                    {job.cancel_requested ? "Cancelling…" : "Cancel"}
                  </button>
                ) : (
                  <button type="button" className="button button--small" onClick={() => onResume(job.id)}>
                    Resume
                  </button>
                )}
              </div>
              <div
                className="progress"
                role="progressbar"
                aria-label={`Progress of ${job.id}`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={pct ?? undefined}
              >
                <div
                  className={`progress__bar${pct === null && job.status === "running" ? " progress__bar--indeterminate" : ""}`}
                  style={{ width: `${pct ?? 0}%` }}
                />
              </div>
              <p className="muted small mono">
                {pct !== null ? `${pct.toFixed(1)}% · ` : ""}
                {progressLabel(job)}
                {job.progress_note ? ` · ${job.progress_note}` : ""}
                {job.peak_rss_mb ? ` · peak ${Math.round(job.peak_rss_mb)} MB` : ""}
              </p>
              {job.status_reason && job.status !== "completed" ? (
                <p className="reason">{job.status_reason.split("\n")[0]}</p>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
