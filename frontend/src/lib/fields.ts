export interface FieldMeta {
  label: string;
  section: string;
  unit?: string;
  help?: string;
  yesNo?: boolean;
  step?: number;
}

export const SECTIONS = [
  "Business",
  "Financial statements",
  "Credit history",
  "Loan terms",
  "Collateral",
  "Account behaviour",
];

export const FIELDS: Record<string, FieldMeta> = {
  district: { label: "District", section: "Business" },
  sme_sector: { label: "Sector", section: "Business" },
  business_age_years: { label: "Business age", section: "Business", unit: "years", step: 0.1 },
  number_of_employees: { label: "Employees", section: "Business", step: 1 },
  digital_payment_usage_score: { label: "Digital payment usage", section: "Business", unit: "0-100", help: "Share of sales and payments made digitally, scored 0-100." },

  annual_revenue_lkr_mn: { label: "Annual revenue", section: "Financial statements", unit: "Rs mn", step: 0.01 },
  net_profit_margin_pct: { label: "Net profit margin", section: "Financial statements", unit: "%", step: 0.1, help: "Leave blank if not available." },
  current_ratio: { label: "Current ratio", section: "Financial statements", step: 0.01, help: "Current assets / current liabilities. Leave blank if not available." },
  debt_service_coverage_ratio: { label: "Debt service coverage ratio (DSCR)", section: "Financial statements", step: 0.01 },
  debt_to_income_ratio: { label: "Debt to income", section: "Financial statements", step: 0.001 },
  financials_age_months: { label: "Age of latest accounts", section: "Financial statements", unit: "months", step: 1 },

  crib_score: { label: "CRIB score", section: "Credit history", step: 1 },
  previous_default_flag: { label: "Previous default on record", section: "Credit history", yesNo: true },
  existing_loans_count: { label: "Other loans outstanding", section: "Credit history", step: 1 },

  loan_type: { label: "Loan type", section: "Loan terms" },
  loan_amount_lkr_mn: { label: "Loan amount", section: "Loan terms", unit: "Rs mn", step: 0.001 },
  loan_term_months: { label: "Term", section: "Loan terms", unit: "months", step: 1 },
  interest_rate_pct: { label: "Interest rate", section: "Loan terms", unit: "%", step: 0.01 },
  rate_type: { label: "Rate type", section: "Loan terms" },
  proposed_installment_lkr: { label: "Proposed monthly instalment", section: "Loan terms", unit: "Rs", step: 1 },
  monthly_installment_lkr: { label: "Monthly instalment", section: "Loan terms", unit: "Rs", step: 1 },

  collateral_type: { label: "Collateral type", section: "Collateral" },
  collateral_value_lkr_mn: { label: "Collateral value", section: "Collateral", unit: "Rs mn", step: 0.001, help: "Blank for unsecured or guarantee-only loans." },
  loan_to_value_ratio: { label: "Loan to value", section: "Collateral", step: 0.001, help: "Filled automatically from amount and collateral value." },

  account_turnover_score: { label: "Account turnover", section: "Account behaviour", unit: "0-100", help: "Recent account inflows against reported revenue, scored 0-100 (55 = in line)." },
  outstanding_balance_lkr_mn: { label: "Outstanding balance", section: "Account behaviour", unit: "Rs mn", step: 0.001 },
  months_since_disbursement: { label: "Months since disbursement", section: "Account behaviour", step: 1 },
  restructured_flag: { label: "Loan has been restructured", section: "Account behaviour", yesNo: true },
  months_since_restructure: { label: "Months since restructure", section: "Account behaviour", step: 1, help: "Only if restructured." },
};

/** Labels for values shown on the report that are computed rather than entered. */
export const REPORT_LABELS: Record<string, string> = {
  province: "Province",
  sector_category: "Sector type",
  repayment_score_12m: "Average repayment score (12m)",
  repayment_score_last_3m: "Repayment score, last 3 months",
  repayment_score_volatility_12m: "Repayment volatility",
  avg_days_past_due_12m: "Average days past due (12m)",
  missed_payments_12m: "Months in arrears (12m)",
  max_days_past_due_12m: "Worst days past due (12m)",
  days_past_due_at_snapshot: "Days past due now",
  moratorium_months_12m: "Months on moratorium (12m)",
  on_moratorium_at_snapshot: "On moratorium now",
};

export const TIER_STYLE: Record<string, string> = {
  "Low (<5%)": "bg-emerald-100 text-emerald-800 ring-emerald-300",
  "Watch (5-15%)": "bg-amber-100 text-amber-800 ring-amber-300",
  "High (15-35%)": "bg-orange-100 text-orange-800 ring-orange-300",
  "Critical (>=35%)": "bg-red-100 text-red-800 ring-red-300",
};
