// The words shown to the reviewer for the codes used by the API.

import type { DocumentStatus, FieldStatus } from "./api";

export const FIELD_LABELS: Record<string, string> = {
  parties: "Parties",
  agreement_date: "Agreement date",
  effective_date: "Effective date",
  governing_law: "Governing law",
  liability_cap: "Liability cap",
};

export const FIELD_STATUS_LABELS: Record<FieldStatus, string> = {
  verified: "Verified",
  needs_review: "Needs review",
  not_found: "Not found",
  approved: "Approved",
  corrected: "Corrected",
};

export const DOCUMENT_STATUS_LABELS: Record<DocumentStatus, string> = {
  uploaded: "Not extracted",
  processing: "Reading",
  completed: "Extracted",
  failed: "Failed",
};

export const REASON_LABELS: Record<string, string> = {
  quote_not_found: "The quote is not in the contract, so this value may be invented.",
  empty_value: "The clause was found, but it does not state a usable value.",
  party_not_in_quote: "At least one party name does not appear in the quote.",
  invalid_date: "This is not a real calendar date.",
  ambiguous_date: "The day and month could be the other way round.",
  date_not_in_quote: "The quote does not contain this date.",
  law_not_in_quote: "The quote does not name this state or country.",
  clause_not_in_quote: "The clause does not match its quote.",
  llm_error: "The AI service did not answer. Try the extraction again, or enter the value.",
  llm_account_error:
    "The AI service refused the request. Check the API key and the account's API access.",
  llm_daily_limit: "The AI service's daily limit is used up. Extract again tomorrow, or enter the value.",
  invalid_llm_response: "The AI gave an unusable answer. Try again, or enter the value.",
  internal_error: "Something went wrong with this field. Try again, or enter the value.",
};
