import { type FormEvent, useState } from "react";
import { type Extraction, messageOf, type Review, sendReview, type Value } from "./api";
import { FIELD_LABELS, FIELD_STATUS_LABELS, REASON_LABELS } from "./labels";

interface Props {
  extraction: Extraction;
  locked: boolean; // nothing can be reviewed while the AI is still reading
  onChange: (updated: Extraction) => void;
}

/** One field: its value beside its source clause, with buttons to approve or correct it. */
export function FieldCard({ extraction, locked, onChange }: Props) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const { field, value, corrected_value: corrected, quote, page, status, reason } = extraction;
  const label = FIELD_LABELS[field] ?? field;
  const reviewed = status === "approved" || status === "corrected";
  const shown = status === "corrected" ? corrected : value;
  // The AI looked and found no clause. If a check failed instead, there would be a reason.
  const missing = value === null && reason === null;
  // The API refuses to approve a date that does not exist.
  const canApprove =
    status !== "approved" && (value !== null || missing) && reason !== "invalid_date";
  const approveLabel = missing
    ? "Confirm it is missing"
    : status === "corrected"
      ? "Use the AI value"
      : "Approve";

  async function send(review: Review) {
    setBusy(true);
    setError("");
    try {
      onChange(await sendReview(extraction.id, review));
      setEditing(false);
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="field" id={`field-${field}`} tabIndex={-1} aria-label={label}>
      <div className="value-side">
        <div className="field-head">
          <h2>{label}</h2>
          <span className={`badge ${status}`}>{FIELD_STATUS_LABELS[status]}</span>
        </div>

        {editing ? (
          <Editor
            field={field}
            label={label}
            initial={shown}
            busy={busy}
            onSave={(newValue) => send({ action: "correct", value: newValue })}
            onCancel={() => {
              setEditing(false);
              setError("");
            }}
          />
        ) : (
          <>
            <ValueText
              value={shown}
              empty={missing || status === "corrected" ? "No such clause" : "No value"}
            />
            {status === "corrected" && (
              <p className="hint">AI value: {value ? asText(value, ", ") : "none"}</p>
            )}
            {reason && !reviewed && (
              <p className="reason">{REASON_LABELS[reason] ?? reason}</p>
            )}
            {!locked && <div className="actions">
              {canApprove && (
                <button
                  type="button"
                  className={status === "needs_review" ? "" : "primary"}
                  disabled={busy}
                  onClick={() => send({ action: "approve" })}
                >
                  {approveLabel}
                </button>
              )}
              <button
                type="button"
                className={status === "needs_review" ? "primary" : ""}
                disabled={busy}
                onClick={() => setEditing(true)}
              >
                {shown === null ? "Add value" : "Correct"}
              </button>
              {shown !== null || (reason && !reviewed) ? (
                <button
                  type="button"
                  className="quiet"
                  disabled={busy}
                  onClick={() => send({ action: "not_in_contract" })}
                >
                  Not in this contract
                </button>
              ) : null}
            </div>}
          </>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </div>

      <div className="source-side">
        <h3>{page === null ? "Source" : `Source, page ${page}`}</h3>
        {quote ? (
          // Line breaks in a PDF come from its layout, so show the quote as running text.
          <blockquote className={page === null ? "unproven" : ""}>
            <span>{quote.replace(/\s+/g, " ")}</span>
          </blockquote>
        ) : (
          <p className="hint">No quote.</p>
        )}
        {quote && page === null && <p className="hint">This text was not found in the contract.</p>}
      </div>
    </section>
  );
}

function ValueText({ value, empty }: { value: Value | null; empty: string }) {
  if (value === null) return <p className="value none">{empty}</p>;
  if (typeof value === "string") return <p className="value">{value}</p>;
  return (
    <ul className="value">
      {value.map((name) => (
        <li key={name}>{name}</li>
      ))}
    </ul>
  );
}

interface EditorProps {
  field: string;
  label: string;
  initial: Value | null;
  busy: boolean;
  onSave: (value: Value) => void;
  onCancel: () => void;
}

function Editor({ field, label, initial, busy, onSave, onCancel }: EditorProps) {
  const isDate = field.endsWith("_date");
  const [text, setText] = useState(() => {
    const start = initial === null ? "" : asText(initial, "\n");
    // A date box can only show a real date, so start empty when the AI value is not one.
    return isDate && !/^\d{4}-\d{2}-\d{2}$/.test(start) ? "" : start;
  });
  const id = `edit-${field}`;

  function save(event: FormEvent) {
    event.preventDefault();
    const names = text.split("\n").map((name) => name.trim()).filter(Boolean);
    onSave(field === "parties" ? names : text);
  }

  return (
    <form className="editor" onSubmit={save}>
      <label htmlFor={id}>
        {field === "parties" ? "Correct names, one per line" : `Correct ${label.toLowerCase()}`}
      </label>
      {field === "parties" || field === "liability_cap" ? (
        <textarea
          id={id}
          rows={4}
          value={text}
          autoFocus
          onChange={(event) => setText(event.target.value)}
        />
      ) : (
        <input
          id={id}
          type={isDate ? "date" : "text"}
          value={text}
          autoFocus
          onChange={(event) => setText(event.target.value)}
        />
      )}
      <div className="actions">
        <button type="submit" className="primary" disabled={busy || !text.trim()}>
          Save
        </button>
        <button type="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function asText(value: Value, separator: string): string {
  return typeof value === "string" ? value : value.join(separator);
}
