// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Position Foundry: build datasets of positions, inspect their diversity,
// filter and browse them, and export selections. Generation runs in the
// background worker; this page only queues jobs and reports their progress.

import { useCallback, useEffect, useMemo, useState } from "react";

import { SpecimenBoard } from "../chessboard/SpecimenBoard";
import { ChessComImport } from "../foundry/ChessComImport";
import { CreateDatasetForm } from "../foundry/CreateDatasetForm";
import { FilterPanel } from "../foundry/FilterPanel";
import { JobStrip } from "../foundry/JobStrip";
import { StatsPanel } from "../foundry/StatsPanel";
import { DATASET_TYPES, datasetType, formatBytes, ownerLabel } from "../foundry/logic";
import { jobsSignature, useJobs } from "../foundry/useJobs";
import { api } from "../services/api";
import { useSession } from "../services/session";
import type { Dataset, DatasetProvenance, DatasetStats, PositionFilters, PositionRow } from "../types/api";

const EXPORT_LIMIT = 100000;

function DatasetList({
  datasets,
  selected,
  onSelect,
  emptyText,
  publicMode,
}: {
  datasets: Dataset[];
  selected: string | null;
  onSelect: (id: string) => void;
  emptyText: string;
  publicMode: boolean;
}) {
  if (datasets.length === 0) return <p className="muted small">{emptyText}</p>;
  return (
    <ul className="datasets">
      {datasets.map((d) => (
        <li key={d.id}>
          <button
            type="button"
            className={`dataset${selected === d.id ? " dataset--active" : ""}`}
            aria-pressed={selected === d.id}
            onClick={() => onSelect(d.id)}
          >
            <span className="dataset__name">{d.name}</span>
            <span className="dataset__meta">
              <span className={`type-tag${datasetType(d.kind).synthetic ? " type-tag--synthetic" : ""}`}>
                {datasetType(d.kind).label}
              </span>
              {ownerLabel(d.owner, publicMode) ? (
                <span className="badge badge--curated">{ownerLabel(d.owner, publicMode)}</span>
              ) : null}
              {d.status !== "available" ? <span className={`badge badge--${d.status}`}>{d.status}</span> : null}
            </span>
            <span className="dataset__meta small muted">
              {d.row_count.toLocaleString()} positions
              {d.size_bytes ? `, ${formatBytes(d.size_bytes)}` : ""}
            </span>
            {!d.available && d.unavailable_reason ? (
              <span className="dataset__warn small">{d.unavailable_reason}</span>
            ) : null}
          </button>
        </li>
      ))}
    </ul>
  );
}

function RemoveDataset({
  dataset,
  onRemoved,
  graceDays,
}: {
  dataset: Dataset;
  onRemoved: () => void;
  /** Public server: removal becomes permanent after this many days. */
  graceDays: number | null;
}) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (!open) {
    return (
      <button type="button" className="button button--quiet" onClick={() => setOpen(true)}>
        Remove…
      </button>
    );
  }
  return (
    <div className="remove">
      {graceDays === null ? (
        <p className="small">
          The dataset folder moves to <span className="mono">trash/</span> inside the data directory. Nothing is
          deleted; empty the trash folder manually to reclaim space. Type <strong className="mono">{dataset.name}</strong>{" "}
          to confirm.
        </p>
      ) : (
        <p className="small">
          The dataset disappears now and is deleted permanently after {graceDays} days. Type{" "}
          <strong className="mono">{dataset.name}</strong> to confirm.
        </p>
      )}
      <div className="field-row">
        <label className="sr-only" htmlFor="confirm-remove">
          Dataset name
        </label>
        <input id="confirm-remove" className="input mono" value={typed} onChange={(e) => setTyped(e.target.value)} />
        <button
          type="button"
          className="button"
          disabled={typed !== dataset.name}
          onClick={() => {
            api
              .removeDataset(dataset.id, typed)
              .then(onRemoved)
              .catch((err: unknown) => setError((err as Error).message));
          }}
        >
          {graceDays === null ? "Move to trash" : "Remove"}
        </button>
        <button type="button" className="button button--quiet" onClick={() => setOpen(false)}>
          Keep
        </button>
      </div>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function PositionBrowser({ dataset }: { dataset: Dataset }) {
  const [filters, setFilters] = useState<PositionFilters>({});
  const [rows, setRows] = useState<PositionRow[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [matching, setMatching] = useState<number | null>(null);
  const [chosen, setChosen] = useState<PositionRow | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    api
      .positions(dataset.id, filters, 0, 50, controller.signal)
      .then((page) => {
        setRows(page.rows);
        setNext(page.next_after);
        setMatching(page.matching);
        setChosen(page.rows[0] ?? null);
      })
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setError((err as Error).message);
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [dataset.id, dataset.row_count, filters]);

  const loadMore = () => {
    if (next === null) return;
    setLoading(true);
    api
      .positions(dataset.id, filters, next, 50)
      .then((page) => {
        setRows((r) => [...r, ...page.rows]);
        setNext(page.next_after);
      })
      .catch((err: unknown) => setError((err as Error).message))
      .finally(() => setLoading(false));
  };

  const exportLimit = Math.min(EXPORT_LIMIT, matching ?? 0);
  return (
    <div className="card">
      <div className="card__head">
        <h2 className="card__title">Positions</h2>
        <span className="small muted mono">{matching === null ? "" : `${matching.toLocaleString()} match`}</span>
      </div>
      <FilterPanel onApply={setFilters} />
      {error ? (
        <div className="notice notice--error">
          <p>{error}</p>
        </div>
      ) : null}
      <div className="browser">
        <div className="browser__list">
          <div className="table-scroll">
            <table className="table table--compact table--select">
              <thead>
                <tr>
                  <th scope="col">Row</th>
                  <th scope="col">Material</th>
                  <th scope="col">Bal.</th>
                  <th scope="col">Phase</th>
                  <th scope="col">Open</th>
                  <th scope="col">Q</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.row_id}
                    className={chosen?.row_id === row.row_id ? "is-selected" : undefined}
                    onClick={() => setChosen(row)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") setChosen(row);
                    }}
                    tabIndex={0}
                    aria-selected={chosen?.row_id === row.row_id}
                  >
                    <td className="mono">{row.row_id}</td>
                    <td className="mono sig">{row.material_signature}</td>
                    <td className="mono">{(row.material_balance_cp / 100).toFixed(1)}</td>
                    <td className="mono">{row.phase.toFixed(2)}</td>
                    <td className="mono">{row.openness_index.toFixed(2)}</td>
                    <td className="mono">
                      {row.quality_score.toFixed(2)}
                      {row.is_quiet ? "" : " ·"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length === 0 && !loading ? <p className="muted small">No positions match these filters.</p> : null}
          <div className="toolbar">
            {next !== null ? (
              <button type="button" className="button" disabled={loading} onClick={loadMore}>
                {loading ? "Loading…" : "Load more"}
              </button>
            ) : null}
            <span className="toolbar__spacer" />
            {matching ? (
              <>
                <a className="button" href={api.exportUrl(dataset.id, filters, "fen", exportLimit)} download>
                  Export FEN
                </a>
                <a className="button" href={api.exportUrl(dataset.id, filters, "csv", exportLimit)} download>
                  Export CSV
                </a>
              </>
            ) : null}
          </div>
          <p className="muted small">
            A dot after the quality score marks a position that is not quiet. Exports contain up to{" "}
            {EXPORT_LIMIT.toLocaleString()} matching positions in row order.
          </p>
        </div>
        <div className="browser__detail">
          {chosen ? (
            <>
              <SpecimenBoard
                fen={chosen.fen}
                turn={chosen.side_to_move === "w" ? "white" : "black"}
                legalMoves={[]}
                lastMove={null}
                checkSquare={null}
                orientation="white"
                disabled
                onMove={() => undefined}
              />
              <p className="mono small fen-line">{chosen.fen}</p>
              <dl className="facts">
                <dt>Origin</dt>
                <dd>
                  {chosen.origin}
                  {chosen.transform ? ` (${chosen.transform})` : ""}
                </dd>
                {chosen.source_game_id ? (
                  <>
                    <dt>Source</dt>
                    <dd className="mono">
                      {chosen.source_game_id}
                      {chosen.source_ply !== null ? `, ply ${chosen.source_ply}` : ""}
                    </dd>
                  </>
                ) : null}
                <dt>To move</dt>
                <dd>{chosen.side_to_move === "w" ? "White" : "Black"}</dd>
                <dt>Quiet</dt>
                <dd>{chosen.is_quiet ? "yes" : "no"}</dd>
                <dt>Bishop pair</dt>
                <dd>
                  {[chosen.bishop_pair_w ? "White" : null, chosen.bishop_pair_b ? "Black" : null]
                    .filter(Boolean)
                    .join(", ") || "neither"}
                </dd>
                <dt>Passed pawns</dt>
                <dd className="mono">
                  {chosen.passed_pawns_w} / {chosen.passed_pawns_b}
                </dd>
                <dt>Flags</dt>
                <dd className="mono">{chosen.quality_flags.length ? chosen.quality_flags.join(", ") : "none"}</dd>
              </dl>
              <a className="button" href={`#/explorer?fen=${encodeURIComponent(chosen.fen)}`}>
                Open in Explorer
              </a>
            </>
          ) : (
            <p className="muted small">Select a position to see it on the board.</p>
          )}
        </div>
      </div>
    </div>
  );
}

function ProvenanceCard({ provenance }: { provenance: DatasetProvenance }) {
  return (
    <div className="card">
      <h2 className="card__title">Source</h2>
      <dl className="facts">
        <dt>Source</dt>
        <dd>
          {provenance.source_url ? (
            <a href={provenance.source_url} rel="noreferrer noopener" target="_blank">
              {provenance.source_name}
            </a>
          ) : (
            provenance.source_name
          )}
        </dd>
        <dt>Licence</dt>
        <dd className="mono">{provenance.licence}</dd>
        {provenance.source_date ? (
          <>
            <dt>Period</dt>
            <dd className="mono">{provenance.source_date}</dd>
          </>
        ) : null}
        {provenance.retrieved_at ? (
          <>
            <dt>Retrieved</dt>
            <dd className="mono">{provenance.retrieved_at}</dd>
          </>
        ) : null}
        {provenance.processing ? (
          <>
            <dt>Processing</dt>
            <dd>{provenance.processing}</dd>
          </>
        ) : null}
        {provenance.notes ? (
          <>
            <dt>Notes</dt>
            <dd>{provenance.notes}</dd>
          </>
        ) : null}
      </dl>
    </div>
  );
}

function SignInCard() {
  const { info } = useSession();
  return (
    <div className="card">
      <h2 className="card__title">Build private datasets</h2>
      <p className="muted small">
        Curated datasets can be browsed and exported by anyone. Sign in with GitHub to create private datasets from
        uploaded PGN files, FEN lists or random play.
      </p>
      {info?.sign_in_available ? (
        <a className="button button--primary" href={api.signInUrl("/#/foundry")}>
          Sign in with GitHub
        </a>
      ) : null}
    </div>
  );
}

/** Shown when there are no datasets: what a dataset is and what to do next. */
function DatasetsIntro({ canCreate }: { canCreate: boolean }) {
  return (
    <div className="card intro">
      <h2 className="card__title">What goes into a dataset</h2>
      <p>
        A dataset is a reproducible sample: the same source, settings and seed always give the same positions. Each
        one is labelled with the kind of evidence it holds.
      </p>
      <dl className="intro__types">
        {Object.entries(DATASET_TYPES).map(([kind, type]) => (
          <div key={kind} className="intro__type">
            <dt className={`type-tag${type.synthetic ? " type-tag--synthetic" : ""}`}>{type.label}</dt>
            <dd className="small muted">{type.description}</dd>
          </div>
        ))}
      </dl>
      {canCreate ? (
        <p className="small">
          To start, choose a source in <strong>New dataset</strong>. A PGN file of real games gives the most useful
          data for experiments; synthetic data is fine for trying the tools.
        </p>
      ) : (
        <p className="small muted">
          Curated datasets from public games appear here once they are published. Signed-in visitors can upload their
          own games.
        </p>
      )}
    </div>
  );
}

export function FoundryPage() {
  const session = useSession();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [stats, setStats] = useState<DatasetStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshDatasets = useCallback(() => {
    api
      .datasets()
      .then((list) => {
        setDatasets(list);
        setError(null);
      })
      .catch((err: unknown) => setError((err as Error).message));
  }, []);

  const [jobs, setJobs] = useJobs(refreshDatasets);
  useEffect(() => refreshDatasets(), [refreshDatasets]);

  const selected = useMemo(() => datasets.find((d) => d.id === selectedId) ?? null, [datasets, selectedId]);
  const browsable = selected !== null && selected.available && selected.row_count > 0;

  useEffect(() => {
    if (!browsable || !selected) {
      setStats(null);
      return;
    }
    const controller = new AbortController();
    setStats(null);
    api
      .datasetStats(selected.id, controller.signal)
      .then(setStats)
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setError((err as Error).message);
      });
    return () => controller.abort();
  }, [browsable, selected?.id, selected?.row_count]);

  const names = useMemo(() => Object.fromEntries(datasets.map((d) => [d.id, d.name])), [datasets]);

  const createAndSelect = async (name: string, params: Record<string, unknown>) => {
    const res = await api.createDataset(name, params);
    setSelectedId(res.dataset.id);
    refreshDatasets();
    setJobs(await api.jobs());
  };

  const runJobAction = (action: (id: string) => Promise<unknown>) => (id: string) => {
    action(id)
      .then(() => api.jobs())
      .then((res) => {
        setJobs(res);
        refreshDatasets();
      })
      .catch((err: unknown) => setError((err as Error).message));
  };

  return (
    <div className="page page--wide">
      <header className="page__header">
        <h1 className="page__title">Explore data</h1>
      </header>
      <p className="lede">
        Every experiment draws its positions from a dataset: a fixed sample of chess positions with a record of where
        they came from and how they were chosen.
      </p>
      {error ? (
        <div className="notice notice--error" role="alert">
          <p>{error}</p>
        </div>
      ) : null}
      <JobStrip
        data={jobs}
        datasetNames={names}
        onCancel={runJobAction(api.cancelJob)}
        onResume={runJobAction(api.resumeJob)}
      />
      <div className="foundry">
        <div className="foundry__side">
          <div className="card">
            <h2 className="card__title">Datasets</h2>
            <DatasetList
              datasets={datasets}
              selected={selectedId}
              onSelect={setSelectedId}
              emptyText={session.canCreate ? "No datasets yet." : "No public datasets are published yet."}
              publicMode={session.isPublic}
            />
          </div>
          {session.canCreate ? (
            <CreateDatasetForm datasets={datasets} publicMode={session.isPublic} onSubmit={createAndSelect} />
          ) : (
            <SignInCard />
          )}
          {session.canCreate && !session.isPublic ? (
            <ChessComImport
              refreshKey={jobs ? jobsSignature(jobs) : ""}
              onQueued={() => {
                api
                  .jobs()
                  .then(setJobs)
                  .catch((err: unknown) => setError((err as Error).message));
              }}
              onBuildDataset={createAndSelect}
            />
          ) : null}
        </div>
        <div className="foundry__main">
          {selected ? (
            <>
              <div className="card">
                <div className="card__head">
                  <h2 className="card__title">{selected.name}</h2>
                  {!session.isPublic || selected.owner === "user" ? (
                    <RemoveDataset
                      dataset={selected}
                      graceDays={session.isPublic ? (session.info?.privacy?.deletion_grace_days ?? 7) : null}
                      onRemoved={() => {
                        setSelectedId(null);
                        refreshDatasets();
                      }}
                    />
                  ) : null}
                </div>
                <p className="dataset__meta">
                  <span className={`type-tag${datasetType(selected.kind).synthetic ? " type-tag--synthetic" : ""}`}>
                    {datasetType(selected.kind).label}
                  </span>
                  <span className="muted small">{datasetType(selected.kind).description}</span>
                </p>
                <p className="muted small mono">
                  {selected.id}, seed {selected.seed}
                  {selected.parent_dataset_id
                    ? `, derived from ${names[selected.parent_dataset_id] ?? selected.parent_dataset_id}`
                    : ""}
                </p>
                {!selected.available ? (
                  <div className="notice">
                    <p>{selected.unavailable_reason ?? "This dataset is not available."}</p>
                  </div>
                ) : selected.row_count === 0 ? (
                  <p className="muted small">
                    {selected.status === "building"
                      ? "No positions written yet. Statistics and browsing appear as each part of the dataset is saved."
                      : "This dataset has no positions."}
                  </p>
                ) : (
                  <StatsPanel stats={stats} />
                )}
              </div>
              {selected.provenance ? <ProvenanceCard provenance={selected.provenance} /> : null}
              {browsable ? <PositionBrowser dataset={selected} /> : null}
            </>
          ) : datasets.length > 0 ? (
            <div className="card">
              <p className="muted">Select a dataset to see its statistics and browse its positions.</p>
            </div>
          ) : (
            <DatasetsIntro canCreate={session.canCreate} />
          )}
        </div>
      </div>
    </div>
  );
}
