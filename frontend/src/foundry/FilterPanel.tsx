// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useState } from "react";

import type { PositionFilters } from "../types/api";
import { type FilterDraft, PRESETS, draftToFilters, emptyDraft } from "./logic";

interface Props {
  onApply: (filters: PositionFilters) => void;
}

/** Filter editor: presets for common selections, every field editable, validated before applying. */
export function FilterPanel({ onApply }: Props) {
  const [draft, setDraft] = useState<FilterDraft>(emptyDraft);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  // -1 marks hand-edited filters, so the preset menu never names filters that no longer apply.
  const [preset, setPreset] = useState(0);

  const apply = (next: FilterDraft, custom = false) => {
    const result = draftToFilters(next);
    if (result.error || !result.filters) {
      setError(result.error ?? "Invalid filters.");
      return;
    }
    if (custom) setPreset(-1);
    setError(null);
    onApply(result.filters);
  };
  const text = (key: keyof FilterDraft, label: string, placeholder = "") => (
    <div className="form-field">
      <label className="label" htmlFor={`flt-${key}`}>
        {label}
      </label>
      <input
        id={`flt-${key}`}
        className="input mono"
        value={String(draft[key])}
        placeholder={placeholder}
        onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
      />
    </div>
  );

  return (
    <div className="filters">
      <div className="filters__row">
        <label className="sr-only" htmlFor="preset">
          Preset
        </label>
        <select
          id="preset"
          className="input select"
          value={preset}
          onChange={(e) => {
            const index = Number(e.target.value);
            if (index < 0) return;
            const next = PRESETS[index]?.draft ?? emptyDraft;
            setPreset(index);
            setDraft(next);
            apply(next);
          }}
        >
          {preset < 0 ? <option value={-1}>Custom filters</option> : null}
          {PRESETS.map((p, i) => (
            <option key={p.label} value={i}>
              {p.label}
            </option>
          ))}
        </select>
        <button type="button" className="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          {open ? "Hide filters" : "Edit filters"}
        </button>
      </div>
      {open ? (
        <div className="filters__body">
          <div className="form-grid">
            {text("phaseMin", "Phase from", "0")}
            {text("phaseMax", "Phase to", "1")}
            {text("opennessMin", "Openness from", "0")}
            {text("opennessMax", "Openness to", "1")}
            {text("balanceMin", "Balance from (pawns)", "-3")}
            {text("balanceMax", "Balance to (pawns)", "3")}
            {text("qualityMin", "Quality at least", "0.7")}
            {text("passedMin", "Passed pawns at least", "1")}
          </div>
          {text("signature", "Exact material signature", "KQRRBBNNPPPPPPPP-KQRRBNNPPPPPPPP")}
          <div className="form-grid">
            <div className="form-field">
              <label className="label" htmlFor="flt-side">
                Side to move
              </label>
              <select
                id="flt-side"
                className="input select"
                value={draft.sideToMove}
                onChange={(e) => setDraft((d) => ({ ...d, sideToMove: e.target.value as FilterDraft["sideToMove"] }))}
              >
                <option value="">Either</option>
                <option value="w">White</option>
                <option value="b">Black</option>
              </select>
            </div>
            <div className="form-field">
              <label className="label" htmlFor="flt-pair">
                Bishop pair
              </label>
              <select
                id="flt-pair"
                className="input select"
                value={draft.bishopPair}
                onChange={(e) => setDraft((d) => ({ ...d, bishopPair: e.target.value as FilterDraft["bishopPair"] }))}
              >
                <option value="">Any</option>
                <option value="white">White has it</option>
                <option value="black">Black has it</option>
                <option value="either">Either side</option>
                <option value="both">Both sides</option>
                <option value="none">Neither side</option>
              </select>
            </div>
          </div>
          <div className="filters__checks">
            <label className="check">
              <input
                type="checkbox"
                checked={draft.quietOnly}
                onChange={(e) => setDraft((d) => ({ ...d, quietOnly: e.target.checked }))}
              />
              Quiet only
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={draft.excludeCheck}
                onChange={(e) => setDraft((d) => ({ ...d, excludeCheck: e.target.checked }))}
              />
              Exclude positions in check
            </label>
          </div>
          {error ? (
            <p className="error-text" role="alert">
              {error}
            </p>
          ) : null}
          <div className="toolbar">
            <button type="button" className="button button--primary" onClick={() => apply(draft, true)}>
              Apply filters
            </button>
            <button
              type="button"
              className="button"
              onClick={() => {
                setDraft(emptyDraft);
                setPreset(0);
                apply(emptyDraft);
              }}
            >
              Clear
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
