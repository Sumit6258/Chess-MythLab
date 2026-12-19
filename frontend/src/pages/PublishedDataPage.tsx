// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Explore data on the public static site: the datasets listed in the published
// research catalogue, read-only. Datasets are created in the local research
// lab; only those with a documented source and licence are ever published.

import { useEffect, useState } from "react";

import { type Catalogue, type CatalogueDataset, ORIGIN_LABELS, loadCatalogue } from "../research/catalogue";

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "Not recorded";
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

/** Load the catalogue once; null while loading. */
export function useCatalogue(): { catalogue: Catalogue | null; error: string | null } {
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    loadCatalogue(controller.signal)
      .then(setCatalogue)
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setError((err as Error).message);
      });
    return () => controller.abort();
  }, []);
  return { catalogue, error };
}

function DatasetCard({ dataset, names }: { dataset: CatalogueDataset; names: Record<string, string> }) {
  const synthetic = dataset.origin_type === "synthetic";
  return (
    <article className="card" aria-labelledby={`ds-${dataset.id}`}>
      <div className="card__head">
        <h2 id={`ds-${dataset.id}`} className="card__title">
          {dataset.name}
        </h2>
        <span className={`type-tag${synthetic ? " type-tag--synthetic" : ""}`}>{ORIGIN_LABELS[dataset.origin_type] ?? dataset.origin_type}</span>
      </div>
      <dl className="facts">
        <dt>Positions</dt>
        <dd>{dataset.position_count.toLocaleString("en-GB")}</dd>
        {dataset.game_count !== null ? (
          <>
            <dt>Games read</dt>
            <dd>{dataset.game_count.toLocaleString("en-GB")}</dd>
          </>
        ) : null}
        <dt>Source</dt>
        <dd>
          {dataset.source_url ? (
            <a href={dataset.source_url} rel="noopener noreferrer">
              {dataset.source ?? dataset.source_url}
            </a>
          ) : (
            (dataset.source ?? "Not recorded")
          )}
        </dd>
        <dt>Licence</dt>
        <dd>{dataset.licence ?? "Not recorded"}</dd>
        {dataset.source_date ? (
          <>
            <dt>Source date</dt>
            <dd>{dataset.source_date}</dd>
          </>
        ) : null}
        {dataset.derived_from ? (
          <>
            <dt>Derived from</dt>
            <dd>{names[dataset.derived_from] ?? dataset.derived_from}</dd>
          </>
        ) : null}
        <dt>Sampling seed</dt>
        <dd className="mono">{dataset.seed}</dd>
        {dataset.input_sha256 ? (
          <>
            <dt>Input SHA-256</dt>
            <dd className="mono">{dataset.input_sha256}</dd>
          </>
        ) : null}
        <dt>Published</dt>
        <dd>{formatDate(dataset.published_at)}</dd>
        <dt>Dataset ID</dt>
        <dd className="mono">{dataset.id}</dd>
      </dl>
      {dataset.processing ? <p className="small">{dataset.processing}</p> : null}
      {dataset.notes ? <p className="small muted">{dataset.notes}</p> : null}
      {synthetic ? (
        <p className="small muted">Generated positions: useful for checking the tools, never evidence about real games.</p>
      ) : null}
    </article>
  );
}

export function PublishedDataPage() {
  const { catalogue, error } = useCatalogue();
  const names = Object.fromEntries((catalogue?.datasets ?? []).map((d) => [d.id, d.name]));
  return (
    <div className="page page--wide">
      <header className="page__header">
        <h1 className="page__title">Explore data</h1>
      </header>
      <p className="lede">
        Every experiment draws its positions from a dataset: a fixed sample of chess positions with a record of where
        they came from and how they were chosen. Datasets are built in the local research lab; the ones listed here
        are published with their source and licence.
      </p>
      {error ? (
        <div className="notice notice--info" role="status">
          <p>{error}</p>
        </div>
      ) : null}
      {catalogue === null && !error ? <p className="muted">Loading the catalogue…</p> : null}
      {catalogue && catalogue.datasets.length === 0 ? (
        <div className="card intro">
          <h2 className="card__title">No datasets published yet</h2>
          <p>
            Public research datasets are being prepared. Each one will list its source, licence, number of positions
            and how it was sampled, so anyone can check where the evidence comes from.
          </p>
          <p className="small muted">
            Personal games and uploads are never published. Only datasets from documented public sources appear here.
          </p>
        </div>
      ) : null}
      {catalogue && catalogue.datasets.length > 0 ? (
        <div className="published">
          {catalogue.datasets.map((d) => (
            <DatasetCard key={d.id} dataset={d} names={names} />
          ))}
        </div>
      ) : null}
    </div>
  );
}
