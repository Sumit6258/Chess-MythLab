// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Export, import and reset of the learning progress. Import never changes
// anything until the file has been read and checked and the person has seen
// what it contains. Merging is the default; replacing, like resetting, needs
// an explicit confirmation, with an export offered first.

import { useRef, useState } from "react";

import {
  type ImportPreview,
  MAX_IMPORT_BYTES,
  ProgressError,
  applyImport,
  exportProgress,
  readImport,
  resetProgress,
} from "./store";

function stamp(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function downloadProgress(): void {
  const url = URL.createObjectURL(new Blob([exportProgress()], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `chess-mythlab-progress-${stamp()}.json`;
  link.click();
  URL.revokeObjectURL(url);
}

const date = (at: number | null) =>
  at === null ? "" : new Date(at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

const many = (n: number, word: string) => `${n.toLocaleString("en")} ${word}${n === 1 ? "" : "s"}`;

export function ProgressBackup() {
  const input = useRef<HTMLInputElement | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [fileName, setFileName] = useState("");
  const [mode, setMode] = useState<"merge" | "replace">("merge");
  const [confirmReplace, setConfirmReplace] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [message, setMessage] = useState<{ kind: "info" | "error"; text: string } | null>(null);

  const choose = async (file: File | undefined) => {
    setPreview(null);
    setMessage(null);
    setMode("merge");
    setConfirmReplace(false);
    if (!file) return;
    setFileName(file.name);
    if (file.size > MAX_IMPORT_BYTES) {
      setMessage({ kind: "error", text: "The file is larger than any progress export (4 MB); nothing was imported." });
      return;
    }
    try {
      setPreview(readImport(await file.text()));
    } catch (error) {
      setMessage({
        kind: "error",
        text: `${error instanceof ProgressError ? error.message : "The file could not be read."} Nothing was changed.`,
      });
    } finally {
      if (input.current) input.current.value = "";
    }
  };

  const apply = () => {
    if (!preview || (mode === "replace" && !confirmReplace)) return;
    applyImport(preview.progress, mode);
    setPreview(null);
    setMessage({
      kind: "info",
      text:
        mode === "merge"
          ? `Merged ${fileName} into this browser's progress.`
          : `This browser's progress was replaced by ${fileName}.`,
    });
  };

  return (
    <div className="backup">
      <div className="toolbar">
        <button type="button" className="button button--primary" onClick={downloadProgress}>
          Export progress
        </button>
        <label className="button backup__file">
          Import progress
          <input
            ref={input}
            type="file"
            accept="application/json,.json"
            className="sr-only"
            onChange={(e) => void choose(e.target.files?.[0])}
          />
        </label>
        <button
          type="button"
          className="button"
          onClick={() => {
            setResetting((r) => !r);
            setConfirmReset(false);
          }}
        >
          Reset progress
        </button>
      </div>

      {preview ? (
        <div className="backup__preview" role="region" aria-label="Import preview">
          <p>
            <strong>{fileName}</strong> holds {many(preview.attempts, "puzzle attempt")},{" "}
            {many(preview.solved, "solved puzzle")}, {many(preview.practice, "practice game")} and{" "}
            {many(preview.reviews, "reviewed game")}
            {preview.from === null ? "." : `, from ${date(preview.from)} to ${date(preview.to)}.`}
            {preview.skipped
              ? ` ${preview.skipped} entr${preview.skipped === 1 ? "y was" : "ies were"} not valid and will be left out.`
              : ""}
          </p>
          <fieldset className="option-set">
            <legend className="label">How to import</legend>
            <label className="check">
              <input type="radio" name="import-mode" checked={mode === "merge"} onChange={() => setMode("merge")} />
              Merge with this browser&apos;s progress (nothing here is removed)
            </label>
            <label className="check">
              <input type="radio" name="import-mode" checked={mode === "replace"} onChange={() => setMode("replace")} />
              Replace this browser&apos;s progress with the file
            </label>
          </fieldset>
          {mode === "replace" ? (
            <div className="backup__warning">
              <p className="small">
                Replacing removes everything recorded in this browser that is not in the file. Export first to keep a
                copy.
              </p>
              <div className="toolbar">
                <button type="button" className="button" onClick={downloadProgress}>
                  Export current progress first
                </button>
              </div>
              <label className="check">
                <input type="checkbox" checked={confirmReplace} onChange={(e) => setConfirmReplace(e.target.checked)} />
                Replace the progress in this browser
              </label>
            </div>
          ) : null}
          <div className="toolbar">
            <button
              type="button"
              className="button button--primary"
              disabled={mode === "replace" && !confirmReplace}
              onClick={apply}
            >
              {mode === "merge" ? "Merge progress" : "Replace progress"}
            </button>
            <button type="button" className="button" onClick={() => setPreview(null)}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {resetting ? (
        <div className="backup__warning" role="region" aria-label="Reset progress">
          <p className="small">
            Resetting deletes the puzzle rating, attempts, solved puzzles, practice results and review history kept in
            this browser. Export first to keep a copy.
          </p>
          <label className="check">
            <input type="checkbox" checked={confirmReset} onChange={(e) => setConfirmReset(e.target.checked)} />
            Delete all progress in this browser
          </label>
          <div className="toolbar">
            <button
              type="button"
              className="button button--primary"
              disabled={!confirmReset}
              onClick={() => {
                resetProgress();
                setResetting(false);
                setConfirmReset(false);
                setMessage({ kind: "info", text: "Progress in this browser was reset." });
              }}
            >
              Delete progress
            </button>
            <button type="button" className="button" onClick={() => setResetting(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {message ? (
        <div className={`notice notice--${message.kind}`} role={message.kind === "error" ? "alert" : "status"}>
          <p>{message.text}</p>
        </div>
      ) : null}
    </div>
  );
}
