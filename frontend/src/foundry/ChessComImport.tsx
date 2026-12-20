// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Local research lab: import one player's games from the Chess.com
// Published-Data API. Nothing is requested until the owner asks: "Find
// months" makes one request, "Import games" queues a background job that
// fetches one month at a time. Imported games stay in the lab, because
// Chess.com grants no licence to redistribute them.

import { useEffect, useMemo, useState } from "react";

import { api } from "../services/api";
import type { ChessComImportRequest, ChessComInfo, ChessComTimeClass, Upload } from "../types/api";

const TIME_CLASSES: { id: ChessComTimeClass; label: string }[] = [
  { id: "bullet", label: "Bullet" },
  { id: "blitz", label: "Blitz" },
  { id: "rapid", label: "Rapid" },
  { id: "daily", label: "Daily" },
];
const USERNAME = /^[A-Za-z0-9_-]{3,25}$/;
const DEFAULT_MONTHS = 3;

/** Months from `first` to `last` inclusive, both YYYY-MM. */
export function monthSpan(first: string, last: string): number {
  const index = (month: string) => {
    const [year = 0, number = 0] = month.split("-").map(Number);
    return year * 12 + number;
  };
  return index(last) - index(first) + 1;
}

export interface ImportForm {
  username: string;
  first: string;
  last: string;
  classes: ChessComTimeClass[];
  ratedOnly: boolean;
  maxGames: string;
  buildDataset: boolean;
  datasetName: string;
  perGame: string;
}

/** Validate the form and build the request body, or return a message saying what to fix. */
export function buildImport(
  form: ImportForm,
  limits: { maxMonths: number; maxGames: number },
): { body: ChessComImportRequest } | { error: string } {
  const username = form.username.trim();
  if (!USERNAME.test(username)) return { error: "A Chess.com username has 3 to 25 letters, digits, _ or -." };
  if (!form.first || !form.last) return { error: "Find the player's months first." };
  const span = monthSpan(form.first, form.last);
  if (span < 1) return { error: "The first month must come before the last month." };
  if (span > limits.maxMonths) return { error: `Choose at most ${limits.maxMonths} months.` };
  const maxGames = Number(form.maxGames);
  if (!Number.isInteger(maxGames) || maxGames < 1 || maxGames > limits.maxGames) {
    return { error: `Max games must be a whole number from 1 to ${limits.maxGames.toLocaleString()}.` };
  }
  let dataset: ChessComImportRequest["dataset"] = null;
  if (form.buildDataset) {
    const name = form.datasetName.trim();
    const perGame = Number(form.perGame);
    if (!name) return { error: "Give the dataset a name, or untick building one." };
    if (!Number.isInteger(perGame) || perGame < 1 || perGame > 50) {
      return { error: "Positions per game must be a whole number from 1 to 50." };
    }
    dataset = { name, max_per_game: perGame };
  }
  return {
    body: {
      username,
      first_month: form.first,
      last_month: form.last,
      time_classes: form.classes.length ? form.classes : null,
      rated_only: form.ratedOnly,
      max_games: maxGames,
      dataset,
    },
  };
}

const initial: ImportForm = {
  username: "",
  first: "",
  last: "",
  classes: [],
  ratedOnly: false,
  maxGames: "2000",
  buildDataset: true,
  datasetName: "",
  perGame: "4",
};

interface Props {
  /** Called with the queued job's ID so the page can refresh its job list. */
  onQueued: (jobId: string) => void;
  /** Bumped by the page whenever jobs change, so finished imports appear. */
  refreshKey: string;
  onBuildDataset: (name: string, params: Record<string, unknown>) => Promise<void>;
}

export function ChessComImport({ onQueued, refreshKey, onBuildDataset }: Props) {
  const [info, setInfo] = useState<ChessComInfo | null>(null);
  const [form, setForm] = useState<ImportForm>(initial);
  const [months, setMonths] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"months" | "import" | null>(null);
  const [queued, setQueued] = useState<string | null>(null);
  const [imports, setImports] = useState<Upload[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    api
      .chessComInfo(controller.signal)
      .then(setInfo)
      .catch(() => setInfo(null));
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    api
      .uploads(controller.signal)
      .then((list) => setImports(list.filter((u) => u.source?.kind === "chesscom")))
      .catch(() => undefined);
    return () => controller.abort();
  }, [refreshKey]);

  const limits = useMemo(
    () => ({ maxMonths: info?.max_months ?? 24, maxGames: info?.max_games ?? 20000 }),
    [info],
  );
  // Chronological order for the selects; the API lists newest first.
  const ordered = useMemo(() => (months ? [...months].reverse() : []), [months]);

  const findMonths = async () => {
    const username = form.username.trim();
    if (!USERNAME.test(username)) {
      setError("A Chess.com username has 3 to 25 letters, digits, _ or -.");
      return;
    }
    setError(null);
    setQueued(null);
    setBusy("months");
    try {
      const res = await api.chessComArchives(username);
      setMonths(res.months);
      const newest = res.months[0] ?? "";
      const first = res.months[Math.min(DEFAULT_MONTHS, res.months.length) - 1] ?? "";
      setForm((f) => ({
        ...f,
        username: res.username,
        first,
        last: newest,
        datasetName: f.datasetName || `Chess.com ${res.username}`,
      }));
      if (res.months.length === 0) setError(`${res.username} has no game archives on Chess.com.`);
    } catch (err) {
      setMonths(null);
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const startImport = async () => {
    const built = buildImport(form, limits);
    if ("error" in built) {
      setError(built.error);
      return;
    }
    setError(null);
    setBusy("import");
    try {
      const res = await api.startChessComImport(built.body);
      setQueued(res.job_id);
      onQueued(res.job_id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const toggleClass = (id: ChessComTimeClass) =>
    setForm((f) => ({
      ...f,
      classes: f.classes.includes(id) ? f.classes.filter((c) => c !== id) : [...f.classes, id],
    }));

  return (
    <div className="card">
      <h2 className="card__title">Import from Chess.com</h2>
      <p className="muted small">
        Fetches one player&apos;s games from the Chess.com Published-Data API, one request at a time. Only standard
        chess is kept, newest month first. Imported games stay in this lab: Chess.com grants no licence to
        redistribute them, so datasets built from them are never published.
      </p>
      {info && !info.contact_configured ? (
        <p className="notice small">
          Chess.com asks API clients to identify themselves. Set <span className="mono">CHESSMYTHLAB_CHESSCOM_CONTACT</span>{" "}
          in <span className="mono">.env</span> to an email address or URL.
        </p>
      ) : null}
      <div className="form-field">
        <label className="label" htmlFor="cc-username">
          Chess.com username
        </label>
        <div className="field-row import-row">
          <input
            id="cc-username"
            className="input mono"
            value={form.username}
            autoComplete="off"
            spellCheck={false}
            onChange={(e) => {
              const username = e.target.value;
              setForm((f) => ({ ...f, username, first: "", last: "" }));
              setMonths(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") void findMonths();
            }}
          />
          <button type="button" className="button" disabled={busy !== null} onClick={() => void findMonths()}>
            {busy === "months" ? "Looking…" : "Find months"}
          </button>
        </div>
      </div>
      {months && months.length > 0 ? (
        <>
          <div className="form-grid">
            <div className="form-field">
              <label className="label" htmlFor="cc-first">
                From
              </label>
              <select
                id="cc-first"
                className="input select"
                value={form.first}
                onChange={(e) => setForm((f) => ({ ...f, first: e.target.value }))}
              >
                {ordered.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label className="label" htmlFor="cc-last">
                To
              </label>
              <select
                id="cc-last"
                className="input select"
                value={form.last}
                onChange={(e) => setForm((f) => ({ ...f, last: e.target.value }))}
              >
                {ordered.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label className="label" htmlFor="cc-max">
                Max games
              </label>
              <input
                id="cc-max"
                className="input mono"
                inputMode="numeric"
                value={form.maxGames}
                onChange={(e) => setForm((f) => ({ ...f, maxGames: e.target.value }))}
              />
            </div>
          </div>
          <fieldset className="option-set">
            <legend className="label">Time classes (none ticked: all)</legend>
            {TIME_CLASSES.map((c) => (
              <label key={c.id} className="check">
                <input type="checkbox" checked={form.classes.includes(c.id)} onChange={() => toggleClass(c.id)} />
                {c.label}
              </label>
            ))}
          </fieldset>
          <label className="check">
            <input
              type="checkbox"
              checked={form.ratedOnly}
              onChange={(e) => setForm((f) => ({ ...f, ratedOnly: e.target.checked }))}
            />
            Rated games only
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={form.buildDataset}
              onChange={(e) => setForm((f) => ({ ...f, buildDataset: e.target.checked }))}
            />
            Build a dataset when the import finishes
          </label>
          {form.buildDataset ? (
            <div className="form-grid">
              <div className="form-field">
                <label className="label" htmlFor="cc-name">
                  Dataset name
                </label>
                <input
                  id="cc-name"
                  className="input"
                  value={form.datasetName}
                  onChange={(e) => setForm((f) => ({ ...f, datasetName: e.target.value }))}
                />
              </div>
              <div className="form-field">
                <label className="label" htmlFor="cc-pergame">
                  Positions per game
                </label>
                <input
                  id="cc-pergame"
                  className="input mono"
                  inputMode="numeric"
                  value={form.perGame}
                  onChange={(e) => setForm((f) => ({ ...f, perGame: e.target.value }))}
                />
              </div>
            </div>
          ) : null}
        </>
      ) : null}
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      {queued ? (
        <p className="small" role="status">
          Import queued. Progress appears in the jobs panel above; it can be cancelled and resumed there.
        </p>
      ) : null}
      {months && months.length > 0 ? (
        <button
          type="button"
          className="button button--primary import-submit"
          disabled={busy !== null}
          onClick={() => void startImport()}
        >
          {busy === "import" ? "Queueing…" : "Import games"}
        </button>
      ) : null}
      {imports.length > 0 ? <ImportedFiles uploads={imports} onBuildDataset={onBuildDataset} /> : null}
    </div>
  );
}

function ImportedFiles({
  uploads,
  onBuildDataset,
}: {
  uploads: Upload[];
  onBuildDataset: (name: string, params: Record<string, unknown>) => Promise<void>;
}) {
  const [error, setError] = useState<string | null>(null);
  const [building, setBuilding] = useState<string | null>(null);
  const build = async (upload: Upload) => {
    const source = upload.source;
    setBuilding(upload.id);
    setError(null);
    try {
      await onBuildDataset(`Chess.com ${source?.username ?? upload.filename}`, {
        kind: "pgn",
        upload_id: upload.id,
        max_games: source?.games ?? null,
        skip_opening_plies: 10,
        max_per_game: 4,
        min_gap_plies: 4,
        seed: 0,
      });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBuilding(null);
    }
  };
  return (
    <div className="imports">
      <h3 className="label">Imported files</h3>
      <ul className="imports__list">
        {uploads.map((u) => {
          const months = u.source?.months ?? [];
          const period =
            months.length > 1 ? `${months[months.length - 1]} to ${months[0]}` : (months[0] ?? "no months");
          return (
            <li key={u.id} className="imports__item">
              <span className="small">
                <span className="mono">{u.source?.username}</span>, {period},{" "}
                {(u.source?.games ?? 0).toLocaleString()} games
                {u.source?.retrieved_at ? <span className="muted">, fetched {u.source.retrieved_at}</span> : null}
              </span>
              <button
                type="button"
                className="button button--small"
                disabled={building !== null}
                onClick={() => void build(u)}
              >
                {building === u.id ? "Queueing…" : "Build dataset"}
              </button>
            </li>
          );
        })}
      </ul>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
