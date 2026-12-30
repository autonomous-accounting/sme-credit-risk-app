# Data protection impact assessment: working draft

**Status: draft, not approved.** Prepared from the code to give a bank's Data Protection Officer a starting point. It
is not legal advice. The bank is expected to be the data controller and must complete, correct and sign it.

The law is the Personal Data Protection Act No. 9 of 2022, amended by Act No. 22 of 2025. Press reports say its core
provisions start on 1 January 2027. **Check the Gazette for what is in force before relying on this.**

## What the app processes

| Data | Where it goes | Why |
|---|---|---|
| Business and loan facts: sector, district, revenue, ratios, CRIB score, previous default, loan terms, collateral | Audit store | Needed by the model |
| 12 months of repayment (existing borrowers) | Audit store | Needed by the model |
| Bank's loan reference | Audit store | Traces an assessment to a loan |
| Score, reasons, officer decision, override reason, outcome | Audit store | Accountability and model checking |
| Officer's ID, name or email, role and branch | Clerk (sign-in service) and audit store | Access control and accountability |

The app does not ask for borrower names, NIC numbers, addresses or contact details. The data is still **personal
data** where the borrower is a sole trader or can be identified through the loan reference.

External services: economic data requests carry only fixed parameters, never borrower data. Clerk holds staff
accounts only, but may store them outside Sri Lanka.

## Risks and controls

| Risk | In place | Still open |
|---|---|---|
| Staff see borrowers they should not | Officers see their own assessments, managers their branch, administrators all; checked in the API and tested | Record who *viewed* an assessment |
| Direct identifiers entered by mistake | No fields for them; loan references that look like an NIC number are refused; on-screen warning | Free-text notes are not checked |
| Automated decisions harm a borrower | The app only suggests; a person records the decision; reasons shown; overrides allowed and logged | Process for a borrower to ask for a review |
| Unfair treatment by location | Model cards disclose that district and province are inputs and removing them cost no measurable accuracy | **Decide whether to drop them**; test fairness on real data |
| Wrong scores: models trained on simulated loans, and predicted defaults run low | Warning on every page; predicted-against-actual report | **Revalidate on the bank's own loans before any real use** |
| Data kept too long | – | **Set a retention period and build deletion**; the app cannot yet delete a record |
| Borrower asks to see or correct data | Lookup by loan reference; corrections are added without erasing history | Written procedure and response times |
| Database leak | Production refuses to start without sign-in and PostgreSQL | Encryption at rest, backups, network rules, penetration test: set by the host |
| Data sent abroad | – | Choose where the app is hosted; review Clerk or use the bank's own sign-in |

## Questions for the bank

1. What is the lawful basis for this processing, and do loan agreements and privacy notices cover it?
2. Does the CRIB agreement allow its score to be used and stored here?
3. Where must the data be hosted, and do Central Bank outsourcing and technology-risk directions apply?
4. How long must assessments be kept?
5. Who handles borrower requests and breach notifications?

**Sign-off:** Data Protection Officer ____________  Date ________
