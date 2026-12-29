// Everything the interface knows about the API: the data types and the calls.

export type DocumentStatus = "uploaded" | "processing" | "completed" | "failed";
export type FieldStatus = "verified" | "needs_review" | "not_found" | "approved" | "corrected";
export type Value = string | string[];

export interface DocumentSummary {
  id: string;
  original_name: string;
  status: DocumentStatus;
  page_count: number;
  created_at: string;
  needs_review_count: number;
  reviewed_count: number;
}

export interface Extraction {
  id: number;
  field: string;
  value: Value | null; // always the original AI value
  corrected_value: Value | null; // with status "corrected", null means "no such clause"
  quote: string | null;
  page: number | null;
  status: FieldStatus;
  reason: string | null;
  model: string;
  prompt_version: string;
}

export interface DocumentDetail extends DocumentSummary {
  extractions: Extraction[];
}

export interface User {
  id: number;
  email: string;
}

export type Review =
  | { action: "approve" }
  | { action: "not_in_contract" }
  | { action: "correct"; value: Value };

export const SIGNED_OUT = "clausetrace:signed-out";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new Error("The server cannot be reached. Check your connection and try again.");
  }
  // An error page from the web server is not JSON, so do not assume that it is.
  const body: unknown = await response.json().catch(() => null);
  if (response.status === 401 && !path.startsWith("/auth/")) {
    window.dispatchEvent(new Event(SIGNED_OUT)); // the session ended while the page was open
  }
  if (!response.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail;
    throw new Error(
      typeof detail === "string" ? detail : `The request failed (error ${response.status}).`,
    );
  }
  return body as T;
}

/** Return the signed-in user, or null when nobody is signed in. */
export async function getUser(): Promise<User | null> {
  const response = await fetch("/api/auth/me").catch(() => null);
  if (response?.status === 401) return null;
  if (!response?.ok) throw new Error("The server cannot be reached. Try again in a moment.");
  return response.json();
}

export function signIn(email: string, password: string): Promise<User> {
  return postJson("/auth/signin", { email, password });
}

export function signUp(email: string, password: string, inviteCode: string): Promise<User> {
  return postJson("/auth/signup", { email, password, invite_code: inviteCode });
}

export async function isInviteRequired(): Promise<boolean> {
  return (await request<{ invite_required: boolean }>("/auth/signup")).invite_required;
}

export function signOut(): Promise<null> {
  return request("/auth/signout", { method: "POST" });
}

export function listDocuments(): Promise<DocumentSummary[]> {
  return request("/documents");
}

export function getDocument(id: string): Promise<DocumentDetail> {
  return request(`/documents/${encodeURIComponent(id)}`);
}

export function uploadDocument(file: File): Promise<DocumentSummary> {
  const form = new FormData();
  form.append("file", file);
  return request("/documents", { method: "POST", body: form });
}

export function startExtraction(id: string): Promise<DocumentDetail> {
  return request(`/documents/${encodeURIComponent(id)}/extract`, { method: "POST" });
}

export function sendReview(extractionId: number, review: Review): Promise<Extraction> {
  return postJson(`/extractions/${extractionId}/review`, review);
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}
