import type { Decision, Kind, OutcomeStatus } from "./api";

export const DECISION_LABELS: Record<Decision, string> = {
  approve: "Approve",
  approve_with_conditions: "Approve with conditions",
  refer: "Refer to credit committee",
  decline: "Decline",
  no_action: "No action needed",
  monitor: "Monitor more closely",
  contact_borrower: "Contact the borrower",
  restructure: "Restructure",
  reduce_exposure: "Reduce exposure",
};

export const DECISIONS: Record<Kind, Decision[]> = {
  application: ["approve", "approve_with_conditions", "refer", "decline"],
  behavioural: ["no_action", "monitor", "contact_borrower", "restructure", "reduce_exposure"],
};

export const OUTCOME_LABELS: Record<OutcomeStatus, string> = {
  performing: "Performing",
  defaulted: "Defaulted (90+ days past due)",
  repaid: "Repaid in full",
  not_disbursed: "Never paid out",
};

/** Same rule as AssessRequest.loan_ref in the backend, which has the final say. */
export function loanRefError(v: string): string | null {
  if (!v) return "Required";
  if (/^(\d{9}[VvXx]|(19|20)\d{10})$/.test(v)) return "This looks like an NIC number. Use the bank's loan or application number.";
  if (!/^[A-Za-z0-9][A-Za-z0-9/_.-]{2,39}$/.test(v)) return "Use 3 to 40 letters, digits or - / _ . with no spaces.";
  return null;
}
