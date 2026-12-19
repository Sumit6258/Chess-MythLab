// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useState } from "react";

import { api } from "../services/api";
import type { Dataset, DatasetKind } from "../types/api";
import { type FormState, buildParams, initialForm } from "./logic";

const KINDS: { kind: DatasetKind; label: string; hint: string }[] = [
  {
    kind: "pgn",
    label: "Real games",
    hint: "Sample positions from real games in a .pgn or .pgn.zst file on this computer.",
  },
  {
    kind: "random",
    label: "Synthetic",
    hint: "Positions from random legal moves. For testing the tools and baselines; never evidence about real games.",
  },
  { kind: "fen_list", label: "Positions", hint: "Import specific positions, one FEN per line." },
  {
    kind: "transform",
    label: "Colour swap",
    hint: "Mirror every position of an existing dataset with colours exchanged. Results are labelled as constructed.",
  },
];

interface Props {
  datasets: Dataset[];
  onSubmit: (name: string, params: Record<string, unknown>) => Promise<void>;
  /** Public server: PGN files are uploaded instead of named by path. */
  publicMode?: boolean;
}

const PUBLIC_PGN_HINT = "Upload a .pgn or .pgn.zst file and sample positions from its games.";

export function CreateDatasetForm({ datasets, onSubmit, publicMode = false }: Props) {
  const [form, setForm] = useState<FormState>(initialForm);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const sources = datasets.filter((d) => d.available && d.status === "available");
  const set = (key: keyof FormState) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const uploading = publicMode && form.kind === "pgn";
  const submit = async () => {
    // Check every field before uploading, so a typo never costs an upload.
    const checked = buildParams(form, uploading ? { uploadId: "pending", requireMaxGames: true } : {});
    if (checked.error !== undefined) {
      setError(checked.error);
      return;
    }
    if (uploading && file === null) {
      setError("Choose a .pgn or .pgn.zst file to upload.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      let params = checked.params;
      if (uploading && file !== null) {
        const upload = await api.uploadPgn(file);
        const built = buildParams(form, { uploadId: upload.id, requireMaxGames: true });
        if (built.error !== undefined) throw new Error(built.error);
        params = built.params;
      }
      await onSubmit(form.name.trim(), params);
      setForm((f) => ({ ...initialForm, kind: f.kind }));
      setFile(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const field = (id: keyof FormState, label: string, extra: Record<string, unknown> = {}) => (
    <div className="form-field">
      <label className="label" htmlFor={`f-${id}`}>
        {label}
      </label>
      <input id={`f-${id}`} className="input mono" value={String(form[id])} onChange={set(id)} {...extra} />
    </div>
  );
  const numeric = { inputMode: "numeric" };

  return (
    <div className="card">
      <h2 className="card__title">New dataset</h2>
      <div className="segmented" role="tablist" aria-label="Dataset source">
        {KINDS.map((k) => (
          <button
            key={k.kind}
            type="button"
            role="tab"
            aria-selected={form.kind === k.kind}
            className={`segmented__item${form.kind === k.kind ? " segmented__item--active" : ""}`}
            onClick={() => setForm((f) => ({ ...f, kind: k.kind }))}
          >
            {k.label}
          </button>
        ))}
      </div>
      <p className="muted small">{uploading ? PUBLIC_PGN_HINT : KINDS.find((k) => k.kind === form.kind)?.hint}</p>
      {field("name", "Name", { placeholder: "e.g. Club games 2026" })}
      {form.kind === "pgn" ? (
        <>
          {uploading ? (
            <div className="form-field">
              <label className="label" htmlFor="f-file">
                PGN file
              </label>
              <input
                id="f-file"
                className="input"
                type="file"
                accept=".pgn,.zst"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </div>
          ) : (
            field("path", "File path", { placeholder: "/Volumes/ChessData/chess-mythlab-data/imports/games.pgn.zst" })
          )}
          <div className="form-grid">
            {field("maxGames", uploading ? "Max games" : "Max games (blank: all)", numeric)}
            {field("skipOpeningPlies", "Skip opening plies", numeric)}
            {field("perGame", "Positions per game", numeric)}
            {field("minGap", "Min gap (plies)", numeric)}
            {field("seed", "Seed", numeric)}
          </div>
        </>
      ) : null}
      {form.kind === "random" ? (
        <div className="form-grid">
          {field("games", "Games", numeric)}
          {field("minPlies", "Min plies", numeric)}
          {field("maxPlies", "Max plies", numeric)}
          {field("perGame", "Positions per game", numeric)}
          {field("seed", "Seed", numeric)}
        </div>
      ) : null}
      {form.kind === "fen_list" ? (
        <div className="form-field">
          <label className="label" htmlFor="f-fenText">
            FENs, one per line (lines starting with # are ignored)
          </label>
          <textarea
            id="f-fenText"
            className="input mono textarea"
            rows={5}
            value={form.fenText}
            onChange={set("fenText")}
          />
        </div>
      ) : null}
      {form.kind === "transform" ? (
        <>
          <div className="form-field">
            <label className="label" htmlFor="f-source">
              Source dataset
            </label>
            <select
              id="f-source"
              className="input select"
              value={form.sourceDatasetId}
              onChange={set("sourceDatasetId")}
            >
              <option value="">Choose a dataset</option>
              {sources.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count.toLocaleString()} positions)
                </option>
              ))}
            </select>
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={form.sourceQuietOnly}
              onChange={(e) => setForm((f) => ({ ...f, sourceQuietOnly: e.target.checked }))}
            />
            Only quiet positions
          </label>
        </>
      ) : null}
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      <button type="button" className="button button--primary" disabled={busy} onClick={() => void submit()}>
        {busy ? (uploading ? "Uploading…" : "Queueing…") : "Create dataset"}
      </button>
    </div>
  );
}
