import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import FollowUp from "@/components/FollowUp";
import type { Assessment } from "@/lib/api";

const { POST, refresh } = vi.hoisted(() => ({ POST: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/components/ApiProvider", () => ({ useApi: () => ({ POST }) }));

const a = {
  id: "a1",
  kind: "application",
  in_line_decisions: ["refer", "decline"],
  decisions: [],
  outcomes: [],
} as unknown as Assessment;

beforeEach(() => {
  POST.mockReset().mockResolvedValue({ data: a, response: new Response("{}") });
  refresh.mockReset();
});
afterEach(cleanup);

const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;

it("saves a decision that follows the suggested action without a reason", async () => {
  render(<FollowUp a={a} canRecordOutcome />);
  expect(button("Save decision").disabled).toBe(true);
  await userEvent.selectOptions(screen.getByLabelText("Your decision"), "refer");
  await userEvent.click(button("Save decision"));
  expect(POST.mock.calls[0][1].body).toEqual({ decision: "refer", reason: null });
  expect(refresh).toHaveBeenCalled();
});

it("blocks an override until a real reason is given", async () => {
  render(<FollowUp a={a} canRecordOutcome />);
  await userEvent.selectOptions(screen.getByLabelText("Your decision"), "approve");
  const reason = screen.getByLabelText(/Reason for the override/);
  await userEvent.type(reason, "too short");
  expect(button("Save decision").disabled).toBe(true);
  await userEvent.type(reason, ", now long enough");
  await userEvent.click(button("Save decision"));
  expect(POST.mock.calls[0][1].body).toEqual({ decision: "approve", reason: "too short, now long enough" });
});

it("keeps what was typed and shows the message when saving fails", async () => {
  POST.mockResolvedValue({ error: { detail: "reason: explain why" }, response: new Response(null, { status: 422 }) });
  render(<FollowUp a={a} canRecordOutcome />);
  await userEvent.selectOptions(screen.getByLabelText("Your decision"), "refer");
  await userEvent.click(button("Save decision"));
  expect((await screen.findByRole("alert")).textContent).toContain("reason: explain why");
  expect((screen.getByLabelText("Your decision") as HTMLSelectElement).value).toBe("refer");
  expect(refresh).not.toHaveBeenCalled();
});

it("asks for a default date only when the loan defaulted, and hides the form from officers", async () => {
  const { rerender } = render(<FollowUp a={a} canRecordOutcome />);
  await userEvent.selectOptions(screen.getByLabelText("Status"), "defaulted");
  await userEvent.type(screen.getByLabelText("Date checked"), "2026-01-31");
  expect(button("Save outcome").disabled).toBe(true);
  await userEvent.type(screen.getByLabelText(/reached 90 days/), "2025-11-30");
  await userEvent.click(button("Save outcome"));
  expect(POST.mock.calls[0][1].body).toEqual({ status: "defaulted", observed_on: "2026-01-31", default_date: "2025-11-30", note: null });
  rerender(<FollowUp a={a} canRecordOutcome={false} />);
  expect(screen.queryByRole("button", { name: "Save outcome" })).toBeNull();
});
