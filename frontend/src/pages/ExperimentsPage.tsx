// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Experiments (Phase 4): the Myth Compiler and experiment builder. A question
// becomes a template, the template becomes a draft spec, the draft is checked
// against real positions, and locking fixes the spec and its positions for good.

import { useCallback, useEffect, useMemo, useState } from "react";

import { DraftView } from "../experiments/DraftView";
import { LockedView } from "../experiments/LockedView";
import { NewExperimentForm } from "../experiments/NewExperimentForm";
import { QuestionPanel } from "../experiments/QuestionPanel";
import { templateTitle } from "../experiments/logic";
import { api } from "../services/api";
import { useSession } from "../services/session";
import type { Dataset, Evaluator, Experiment, ExperimentTemplate, ParseResult } from "../types/api";

function ExperimentList({
  experiments,
  templates,
  selected,
  onSelect,
  emptyText,
}: {
  experiments: Experiment[];
  templates: ExperimentTemplate[];
  selected: string | null;
  onSelect: (id: string) => void;
  emptyText: string;
}) {
  if (experiments.length === 0) return <p className="muted small">{emptyText}</p>;
  return (
    <ul className="datasets">
      {experiments.map((e) => (
        <li key={e.id}>
          <button
            type="button"
            className={`dataset${selected === e.id ? " dataset--active" : ""}`}
            aria-pressed={selected === e.id}
            onClick={() => onSelect(e.id)}
          >
            <span className="dataset__name">{e.title}</span>
            <span className="dataset__meta mono">
              <span className={`badge badge--${e.status}`}>{e.status}</span>{" "}
              {e.owner === "public" ? <span className="badge badge--curated">curated</span> : null} {e.id}
              {e.status === "locked" ? ` · ${e.unit_count.toLocaleString()} units` : ""}
            </span>
            <span className="dataset__meta small muted">{templateTitle(templates, e.template)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function ExperimentsPage() {
  const session = useSession();
  const [templates, setTemplates] = useState<ExperimentTemplate[]>([]);
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [evaluators, setEvaluators] = useState<Evaluator[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Experiment | null>(null);
  const [building, setBuilding] = useState<ParseResult | null | false>(false);
  const [error, setError] = useState<string | null>(null);

  const refreshList = useCallback(() => {
    api
      .experiments()
      .then(setExperiments)
      .catch((err: unknown) => setError((err as Error).message));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const fail = (err: unknown) => {
      if ((err as Error).name !== "AbortError") setError((err as Error).message);
    };
    api.templates(controller.signal).then(setTemplates).catch(fail);
    api.experiments(controller.signal).then(setExperiments).catch(fail);
    api.datasets(controller.signal).then(setDatasets).catch(fail);
    api.evaluators(controller.signal).then(setEvaluators).catch(fail);
    return () => controller.abort();
  }, []);

  const loadSelected = useCallback((id: string) => {
    api
      .experiment(id)
      .then((exp) => {
        setSelected(exp);
        setError(null);
      })
      .catch((err: unknown) => setError((err as Error).message));
  }, []);

  useEffect(() => {
    if (selectedId) loadSelected(selectedId);
    else setSelected(null);
  }, [selectedId, loadSelected]);

  const open = (id: string) => {
    setBuilding(false);
    setSelectedId(id);
    refreshList();
    loadSelected(id);
  };

  const maxUnits = session.isPublic ? (session.info?.limits?.units_per_experiment ?? null) : null;
  const canModify = useMemo(
    () => selected !== null && session.canCreate && (!session.isPublic || selected.owner === "user"),
    [selected, session.canCreate, session.isPublic],
  );

  return (
    <div className="page page--wide">
      <header className="page__header">
        <h1 className="page__title">Experiments</h1>
      </header>
      <p className="lede">
        State a principle, compile it into a testable specification, check it against real positions, and lock it
        before anything is evaluated.
      </p>
      {error ? (
        <div className="notice notice--error" role="alert">
          <p>{error}</p>
        </div>
      ) : null}
      <div className="foundry">
        <div className="foundry__side">
          <div className="card">
            <div className="card__head">
              <h2 className="card__title">Experiments</h2>
              {session.canCreate ? (
                <button
                  type="button"
                  className="button button--small"
                  onClick={() => {
                    setSelectedId(null);
                    setBuilding(null);
                  }}
                >
                  New
                </button>
              ) : null}
            </div>
            <ExperimentList
              experiments={experiments}
              templates={templates}
              selected={selectedId}
              onSelect={(id) => {
                setBuilding(false);
                setSelectedId(id);
              }}
              emptyText={
                session.canCreate ? "No experiments yet. Ask a question to start one." : "No curated experiments yet."
              }
            />
          </div>
          {session.canCreate ? (
            <QuestionPanel
              onUse={(result) => {
                setSelectedId(null);
                setBuilding(result);
              }}
            />
          ) : (
            <div className="card">
              <h2 className="card__title">Build experiments</h2>
              <p className="muted small">
                Curated experiments and their positions can be browsed by anyone. Sign in with GitHub to compile
                questions and build private experiments on curated or private datasets.
              </p>
              {session.info?.sign_in_available ? (
                <a className="button button--primary" href={api.signInUrl("/#/experiments")}>
                  Sign in with GitHub
                </a>
              ) : null}
            </div>
          )}
        </div>
        <div className="foundry__main">
          {building !== false && session.canCreate ? (
            <NewExperimentForm
              key={building?.text ?? "blank"}
              templates={templates}
              datasets={datasets}
              evaluators={evaluators}
              parsed={building}
              maxUnits={maxUnits}
              onCreated={(exp) => open(exp.id)}
              onCancel={() => setBuilding(false)}
            />
          ) : selected ? (
            selected.status === "draft" ? (
              <DraftView
                key={selected.id}
                experiment={selected}
                evaluators={evaluators}
                maxUnits={maxUnits}
                canModify={canModify}
                onChanged={(next) => {
                  if (next) setSelected(next);
                  else loadSelected(selected.id);
                  refreshList();
                }}
                onRemoved={() => {
                  setSelectedId(null);
                  refreshList();
                }}
              />
            ) : (
              <LockedView
                key={selected.id}
                experiment={selected}
                canModify={canModify}
                canRun={session.canCreate}
                onOpen={open}
              />
            )
          ) : (
            <div className="card">
              <p className="muted">Select an experiment, or ask a question to build a new one.</p>
              <p className="muted small">
                Supported principles so far: {templates.map((t) => t.principle).join(" · ") || "loading…"}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
