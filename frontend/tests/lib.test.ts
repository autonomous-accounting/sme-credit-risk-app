import { describe, expect, it } from "vitest";
import { ApiError, unwrap } from "@/lib/api";
import { loanRefError } from "@/lib/decisions";
import { logit, monthLabel, num, pct, sigmoid } from "@/lib/format";

describe("loan reference", () => {
  it.each(["SME-2026-001", "APP/77", "100234567890", "a_1"])("accepts %s", (v) => expect(loanRefError(v)).toBeNull());
  it.each(["", "ab", "Nimal Perera", "-abc", "853400937V", "853400937x", "198534000937", "x".repeat(41)])("refuses '%s'", (v) =>
    expect(loanRefError(v)).toBeTruthy(),
  );
});

describe("format", () => {
  it("shows a dash for missing values and never 'null' or 'NaN'", () => {
    expect([pct(null), pct(undefined), num(null), num(NaN)]).toEqual(["–", "–", "–", "–"]);
  });
  it("formats percentages, numbers and months", () => {
    expect([pct(0.0549), num(1234567), num(12.34), monthLabel("2026-11")]).toEqual(["5.5%", "1,234,567", "12.3", "Nov 2026"]);
  });
  it("logit and sigmoid are inverses", () => expect(sigmoid(logit(0.17))).toBeCloseTo(0.17, 12));
});

describe("unwrap", () => {
  const reply = (status: number, error: unknown) => Promise.resolve({ error, response: new Response(null, { status }) });
  it("returns the data", async () => expect(await unwrap(Promise.resolve({ data: { a: 1 }, response: new Response("{}") }))).toEqual({ a: 1 }));
  it("keeps the backend's message and status", async () => {
    const e = (await unwrap(reply(422, { detail: "crib_score: required" })).catch((x) => x)) as ApiError;
    expect(e).toBeInstanceOf(ApiError);
    expect([e.message, e.status]).toEqual(["crib_score: required", 422]);
  });
  it("names the field in a validation list", async () => {
    const detail = [{ loc: ["body", "loan_ref"], msg: "Field required" }];
    await expect(unwrap(reply(422, { detail }))).rejects.toThrow("loan_ref: Field required");
  });
});
