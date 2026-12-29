import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import {
  type DocumentDetail,
  type Extraction,
  getDocument,
  messageOf,
  startExtraction,
} from "../api";
import { FieldCard } from "../FieldCard";
import { FIELD_LABELS } from "../labels";
import { FieldSkeleton, ReviewSkeleton } from "../Skeleton";

const POLL_MS = 1500;
const FIELDS = Object.keys(FIELD_LABELS);

export default function ReviewPage() {
  const { id = "" } = useParams();
  const location = useLocation();
  const [document, setDocument] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState<string>(location.state?.problem ?? "");
  const processing = document?.status === "processing";

  // Load the contract, and keep asking while extraction is running.
  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;

    async function load() {
      let again = true;
      try {
        const latest = await getDocument(id);
        if (stopped) return;
        setDocument(latest);
        again = latest.status === "processing";
      } catch (reason) {
        if (stopped) return;
        setError(messageOf(reason));
        again = processing; // one failed check should not end the wait
      }
      if (again) timer = window.setTimeout(load, POLL_MS);
    }

    load();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [id, processing]);

  async function extract() {
    setError("");
    try {
      setDocument(await startExtraction(id));
    } catch (reason) {
      setError(messageOf(reason));
    }
  }

  function replace(updated: Extraction) {
    setDocument(
      (current) =>
        current && {
          ...current,
          extractions: current.extractions.map((item) => (item.id === updated.id ? updated : item)),
        },
    );
  }

  if (!document) {
    if (!error) return <ReviewSkeleton />;
    return (
      <div className="empty">
        <h1>This contract cannot be shown</h1>
        <p role="alert">{error}</p>
        <Link to="/" className="button primary">Go to all contracts</Link>
      </div>
    );
  }

  const byField = new Map(document.extractions.map((item) => [item.field, item]));
  const activeField = FIELDS.find((field) => !byField.has(field)); // fields are read in order
  const first = document.extractions[0];

  return (
    <>
      <nav className="page-nav">
        <Link to="/" className="button">← All contracts</Link>
      </nav>
      <div className="title-row">
        <div>
          <h1>{document.original_name}</h1>
          <p className="hint">
            {document.page_count} {document.page_count === 1 ? "page" : "pages"}
            {first && ` · ${first.model}, prompt ${first.prompt_version}`}
          </p>
        </div>
        <button type="button" onClick={extract} disabled={processing}>
          {document.extractions.length > 0 ? "Extract again" : "Extract"}
        </button>
      </div>

      {error && <p className="error" role="alert">{error}</p>}
      <Summary document={document} />

      {FIELDS.map((field) => {
        const extraction = byField.get(field);
        if (extraction) {
          return (
            <FieldCard
              key={extraction.id}
              extraction={extraction}
              locked={processing}
              onChange={replace}
            />
          );
        }
        return (
          processing && <FieldSkeleton key={field} field={field} active={field === activeField} />
        );
      })}

      {document.status === "completed" && (
        <p className="hint">Extracting again keeps every field you approved or corrected.</p>
      )}
    </>
  );
}

/** The bar at the top: how far the AI is, and then how far the reviewer is. */
function Summary({ document }: { document: DocumentDetail }) {
  const { status, extractions } = document;
  const flagged = extractions.filter((item) => item.status === "needs_review");
  const reviewed = extractions.filter(
    (item) => item.status === "approved" || item.status === "corrected",
  );
  // Flagged fields come first, then the ones nobody has looked at yet.
  const next = flagged[0] ?? extractions.find((item) => !reviewed.includes(item));

  if (status === "uploaded" || status === "failed") {
    return (
      <p className="summary" role="status">
        {status === "failed"
          ? "The extraction stopped before it finished. Run it again."
          : "This contract has not been extracted yet."}
      </p>
    );
  }

  const processing = status === "processing";
  const done = processing ? extractions.length : reviewed.length;
  const finished = !processing && done === FIELDS.length;

  function goToNext() {
    const card = window.document.getElementById(`field-${next?.field}`);
    card?.scrollIntoView({ block: "center" });
    card?.focus({ preventScroll: true });
  }

  return (
    <div className={finished ? "summary finished" : "summary"}>
      <div className="summary-text">
        <p role="status">
          <strong>
            {processing
              ? `Reading the contract: ${done} of ${FIELDS.length} fields done`
              : finished
                ? "All fields are reviewed"
                : `${done} of ${FIELDS.length} fields reviewed`}
          </strong>
          <span className="hint">
            {processing
              ? "This usually takes 30 to 60 seconds, or longer when the AI service is busy."
              : finished
                ? "You can still correct any value."
                : flagged.length > 0
                  ? `${flagged.length} did not pass the checks and ${flagged.length === 1 ? "needs" : "need"} your decision.`
                  : "Every value passed the checks. Compare each one with its source."}
          </span>
        </p>
        {finished && <Link to="/" className="button primary">Upload another</Link>}
        {!processing && !finished && next && (
          <button type="button" className="primary" onClick={goToNext}>
            Next field to review
          </button>
        )}
      </div>
      <div className="track" aria-hidden="true">
        <span
          className={processing ? "fill reading" : "fill"}
          style={{ width: `${(done / FIELDS.length) * 100}%` }}
        />
      </div>
    </div>
  );
}
