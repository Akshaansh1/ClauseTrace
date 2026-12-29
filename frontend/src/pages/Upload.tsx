import { type DragEvent, type FormEvent, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import {
  type DocumentSummary,
  listDocuments,
  messageOf,
  startExtraction,
  uploadDocument,
} from "../api";
import { DOCUMENT_STATUS_LABELS, FIELD_LABELS } from "../labels";
import { ListSkeleton } from "../Skeleton";

const MAX_BYTES = 10 * 1024 * 1024;
const POLL_MS = 3000;
const FIELD_COUNT = Object.keys(FIELD_LABELS).length;

export function UploadPage() {
  return (
    <>
      <section className="hero">
        <div>
          <h1>Every answer, traced to its clause</h1>
          <p>
            Upload a contract to find its parties, dates, governing law and liability cap. Each
            value comes with the exact words that support it.
          </p>
        </div>
        <UploadForm />
      </section>
      <ContractList />
    </>
  );
}

function UploadForm() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function choose(chosen: File | undefined) {
    if (!chosen) return;
    const tooLarge = chosen.size > MAX_BYTES;
    setFile(tooLarge ? null : chosen);
    setError(tooLarge ? "The file is larger than 10 MB." : "");
  }

  function drop(event: DragEvent) {
    event.preventDefault(); // otherwise the browser opens the file
    setDragging(false);
    if (!busy) choose(event.dataTransfer.files[0]);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const document = await uploadDocument(file);
      // The contract is saved now. If extraction cannot start, the review page says why.
      const problem = await startExtraction(document.id).then(() => "", messageOf);
      navigate(`/documents/${document.id}`, { state: { problem } });
    } catch (reason) {
      setError(messageOf(reason));
      setBusy(false);
    }
  }

  return (
    <form className="upload" onSubmit={submit}>
      <label
        className={`dropzone${dragging ? " dragging" : ""}${file ? " chosen" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
      >
        <input
          id="file"
          type="file"
          className="visually-hidden"
          accept="application/pdf,.pdf"
          disabled={busy}
          onChange={(event) => {
            choose(event.target.files?.[0]);
            event.target.value = ""; // so that the same file can be chosen again
          }}
        />
        <strong>{file ? file.name : "Drop a PDF here, or choose a file"}</strong>
        <span className="hint">
          {file
            ? `${formatSize(file.size)} · Choose another file`
            : "PDF with selectable text, up to 10 MB"}
        </span>
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      <button type="submit" className="primary large" disabled={!file || busy}>
        {busy ? "Uploading…" : "Upload and extract"}
      </button>
      <p className="hint">
        The text is sent to an outside AI service, which may use it to improve its products. Use
        public contracts only.
      </p>
    </form>
  );
}

function ContractList() {
  const [documents, setDocuments] = useState<DocumentSummary[] | null>(null);
  const [error, setError] = useState("");

  // Load the list, and keep it up to date while a contract is being read.
  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;

    async function load() {
      try {
        const latest = await listDocuments();
        if (stopped) return;
        setDocuments(latest);
        setError("");
        if (latest.some((document) => document.status === "processing")) {
          timer = window.setTimeout(load, POLL_MS);
        }
      } catch (reason) {
        if (!stopped) setError(messageOf(reason));
      }
    }

    load();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  return (
    <section>
      <h2 className="section-title">Your contracts</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {!documents && !error && <ListSkeleton />}
      {documents?.length === 0 && (
        <p className="empty">No contracts yet. Upload one to see its clauses here.</p>
      )}
      {documents && documents.length > 0 && (
        <ul className="contracts">
          {documents.map((document) => (
            <li key={document.id}>
              <Link to={`/documents/${document.id}`} className="contract">
                <span className="contract-text">
                  <strong>{document.original_name}</strong>
                  <span className="hint">
                    {document.page_count} {document.page_count === 1 ? "page" : "pages"} ·{" "}
                    {new Date(document.created_at).toLocaleDateString(undefined, {
                      dateStyle: "medium",
                    })}
                  </span>
                </span>
                <Progress document={document} />
                <span className="arrow" aria-hidden="true">→</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Progress({ document }: { document: DocumentSummary }) {
  const { status, needs_review_count: open, reviewed_count: reviewed } = document;
  if (status === "processing") return <span className="badge pending">Reading</span>;
  if (status !== "completed") {
    return <span className="badge needs_review">{DOCUMENT_STATUS_LABELS[status]}</span>;
  }
  if (open > 0) return <span className="badge needs_review">{open} to check</span>;
  if (reviewed === FIELD_COUNT) return <span className="badge approved">Reviewed</span>;
  return (
    <span className="badge not_found">
      {reviewed} of {FIELD_COUNT} reviewed
    </span>
  );
}

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
