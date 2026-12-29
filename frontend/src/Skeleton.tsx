// Grey shapes shown while something loads. They have the size of what will replace them, so the
// page does not jump. Screen readers skip them: the text next to them says what is happening.

import { FIELD_LABELS } from "./labels";

function Bar({ width }: { width: string }) {
  return <span className="skeleton" style={{ width }} />;
}

export function ListSkeleton() {
  return (
    <ul className="contracts" aria-hidden="true">
      {["42%", "58%", "36%"].map((width) => (
        <li key={width} className="contract">
          <div className="contract-text">
            <Bar width={width} />
            <Bar width="22%" />
          </div>
        </li>
      ))}
    </ul>
  );
}

export function FieldSkeleton({ field, active = false }: { field: string; active?: boolean }) {
  return (
    <section className={active ? "field waiting active" : "field waiting"} aria-hidden="true">
      <div className="value-side">
        <div className="field-head">
          <h2>{FIELD_LABELS[field]}</h2>
          <span className="badge pending">{active ? "Reading" : "Waiting"}</span>
        </div>
        <Bar width="65%" />
        <Bar width="40%" />
      </div>
      <div className="source-side">
        <Bar width="30%" />
        <Bar width="95%" />
        <Bar width="80%" />
      </div>
    </section>
  );
}

export function ReviewSkeleton() {
  return (
    <>
      <p className="visually-hidden" role="status">Loading the contract.</p>
      <div className="title-skeleton" aria-hidden="true">
        <Bar width="45%" />
        <Bar width="20%" />
      </div>
      {Object.keys(FIELD_LABELS).map((field) => (
        <FieldSkeleton key={field} field={field} />
      ))}
    </>
  );
}
