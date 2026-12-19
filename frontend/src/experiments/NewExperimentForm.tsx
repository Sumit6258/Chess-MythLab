// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Create a draft from a template: parameters, datasets, evaluator and sample size.
// The server validates everything again and answers with the stored spec.

import { useEffect, useMemo, useState } from "react";

import { api } from "../services/api";
import type {
  CreateExperimentBody,
  Dataset,
  Evaluator,
  Experiment,
  ExperimentTemplate,
  ParameterValue,
  ParseResult,
} from "../types/api";
import { initialParameters, originsFor, parameterFromInput, valueText } from "./logic";

const ORIGIN_LABELS: Record<string, string> = {
  game_derived: "Positions from games",
  imported_fen: "Imported FEN lists",
};

interface Props {
  templates: ExperimentTemplate[];
  datasets: Dataset[];
  evaluators: Evaluator[];
  parsed: ParseResult | null;
  maxUnits: number | null;
  onCreated: (experiment: Experiment) => void;
  onCancel: () => void;
}

export function NewExperimentForm({ templates, datasets, evaluators, parsed, maxUnits, onCreated, onCancel }: Props) {
  const [templateId, setTemplateId] = useState(parsed?.template ?? templates[0]?.id ?? "");
  const template = useMemo(() => templates.find((t) => t.id === templateId) ?? null, [templates, templateId]);
  const [parameters, setParameters] = useState<Record<string, ParameterValue>>({});
  const [chosen, setChosen] = useState<string[]>([]);
  const [origins, setOrigins] = useState<string[]>(["game_derived"]);
  // Origins follow the chosen datasets until they are changed by hand.
  const [originsTouched, setOriginsTouched] = useState(false);
  const usable = useMemo(() => evaluators.filter((e) => e.usable), [evaluators]);
  const [profile, setProfile] = useState(usable[0]?.profile_id ?? "");
  const [title, setTitle] = useState("");
  const [units, setUnits] = useState(String(Math.min(400, maxUnits ?? 400)));
  const [seed, setSeed] = useState("0");
  const [perGroup, setPerGroup] = useState("2");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (template) setParameters(initialParameters(template, parsed));
  }, [template, parsed]);
  useEffect(() => {
    if (!profile && usable[0]) setProfile(usable[0].profile_id);
  }, [profile, usable]);

  const available = datasets.filter((d) => d.available && d.row_count > 0);
  useEffect(() => {
    if (originsTouched || !template) return;
    const kinds = datasets.filter((d) => chosen.includes(d.id)).map((d) => d.kind);
    setOrigins(originsFor(kinds, template.origins));
  }, [chosen, datasets, template, originsTouched]);
  const toggle = (list: string[], value: string) =>
    list.includes(value) ? list.filter((v) => v !== value) : [...list, value];

  const submit = () => {
    if (!template) return;
    const body: CreateExperimentBody = {
      template_id: template.id,
      template_version: template.version,
      parameters,
      title: title.trim() || null,
      question: parsed?.text ?? template.principle,
      datasets: chosen,
      origins,
      engine_profile_id: profile,
      n_units: Number(units),
      seed: Number(seed),
      max_units_per_group: Number(perGroup),
    };
    setBusy(true);
    setError(null);
    api
      .createExperiment(body)
      .then((res) => onCreated(res.experiment))
      .catch((err: unknown) => setError((err as Error).message))
      .finally(() => setBusy(false));
  };

  const problems: string[] = [];
  if (chosen.length === 0) problems.push("Choose at least one dataset.");
  if (origins.length === 0) problems.push("Choose at least one origin.");
  if (!profile) problems.push("No engine profile can evaluate locked experiments yet.");
  if (maxUnits !== null && Number(units) > maxUnits) {
    problems.push(`At most ${maxUnits.toLocaleString()} units per experiment are allowed here.`);
  }

  return (
    <div className="card">
      <div className="card__head">
        <h2 className="card__title">New experiment</h2>
        <button type="button" className="button button--quiet" onClick={onCancel}>
          Close
        </button>
      </div>
      <div className="form-field">
        <label className="label" htmlFor="x-template">
          Template
        </label>
        <select
          id="x-template"
          className="input select"
          value={templateId}
          onChange={(e) => setTemplateId(e.target.value)}
        >
          {templates.map((t) => (
            <option key={`${t.id}.${t.version}`} value={t.id}>
              {t.title} (v{t.version})
            </option>
          ))}
        </select>
      </div>
      {template ? (
        <>
          <p className="small">{template.principle}</p>
          <p className="muted small">{template.description}</p>
          <p className="muted small">
            Arms: {template.arms.map((a) => `${a.id} (${a.label})`).join(", ")}. Owner: {template.owner}
          </p>
          <div className="form-grid form-grid--two">
            {Object.entries(template.parameters).map(([name, parameter]) => (
              <div className="form-field" key={name}>
                <label className="label" htmlFor={`x-p-${name}`}>
                  {parameter.label.replace(/\s*\(.*\)$/, "")}
                </label>
                <select
                  id={`x-p-${name}`}
                  className="input select"
                  value={String(parameters[name] ?? parameter.default)}
                  onChange={(e) =>
                    setParameters((p) => ({ ...p, [name]: parameterFromInput(template, name, e.target.value) }))
                  }
                >
                  {parameter.values.map((v) => (
                    <option key={String(v)} value={String(v)}>
                      {valueText(template, name, v, parameters)}
                    </option>
                  ))}
                </select>
                {/\((.*)\)$/.exec(parameter.label) ? (
                  <p className="small muted">{/\((.*)\)$/.exec(parameter.label)?.[1]}</p>
                ) : null}
              </div>
            ))}
          </div>
          <fieldset className="fieldset">
            <legend className="label">Datasets</legend>
            {available.length === 0 ? <p className="muted small">No available datasets yet.</p> : null}
            {available.map((d) => (
              <label className="check" key={d.id}>
                <input
                  type="checkbox"
                  checked={chosen.includes(d.id)}
                  onChange={() => setChosen((c) => toggle(c, d.id))}
                />
                {d.name} <span className="muted mono small">{d.row_count.toLocaleString()}</span>
              </label>
            ))}
          </fieldset>
          <fieldset className="fieldset">
            <legend className="label">Position origins</legend>
            {template.origins.map((o) => (
              <label className="check" key={o}>
                <input
                  type="checkbox"
                  checked={origins.includes(o)}
                  onChange={() => {
                    setOriginsTouched(true);
                    setOrigins((c) => toggle(c, o));
                  }}
                />
                {ORIGIN_LABELS[o] ?? o}
              </label>
            ))}
          </fieldset>
          <div className="form-field">
            <label className="label" htmlFor="x-profile">
              Engine profile
            </label>
            <select id="x-profile" className="input select" value={profile} onChange={(e) => setProfile(e.target.value)}>
              {evaluators.map((e) => (
                <option key={e.profile_id} value={e.profile_id} disabled={!e.usable}>
                  {e.name} · {e.limit}
                  {e.usable ? "" : " (not usable)"}
                </option>
              ))}
            </select>
            {evaluators
              .filter((e) => !e.usable)
              .map((e) => (
                <p key={e.profile_id} className="muted small">
                  {e.name}: {e.reason}
                </p>
              ))}
          </div>
          <div className="form-grid">
            <div className="form-field">
              <label className="label" htmlFor="x-units">
                Units
              </label>
              <input id="x-units" className="input mono" inputMode="numeric" value={units} onChange={(e) => setUnits(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="label" htmlFor="x-seed">
                Seed
              </label>
              <input id="x-seed" className="input mono" inputMode="numeric" value={seed} onChange={(e) => setSeed(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="label" htmlFor="x-group">
                Units per game
              </label>
              <input
                id="x-group"
                className="input mono"
                inputMode="numeric"
                value={perGroup}
                onChange={(e) => setPerGroup(e.target.value)}
              />
            </div>
          </div>
          <div className="form-field">
            <label className="label" htmlFor="x-title">
              Title (optional)
            </label>
            <input id="x-title" className="input" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
        </>
      ) : null}
      {problems.length ? (
        <ul className="small muted">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      ) : null}
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      <button
        type="button"
        className="button button--primary"
        disabled={busy || problems.length > 0 || !template}
        onClick={submit}
      >
        {busy ? "Creating…" : "Create draft"}
      </button>
    </div>
  );
}
