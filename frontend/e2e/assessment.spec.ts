import { expect, test, type Page } from "@playwright/test";

async function runExample(page: Page, kind: "application" | "behavioural", ref: string) {
  await page.goto(`/assess/${kind}`);
  await expect(page.getByLabel("Loan or application reference")).toBeVisible();
  await page.getByRole("button", { name: "Load example" }).click();
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await page.getByRole("button", { name: "Run assessment" }).click();
  await expect(page.getByText("Loan reference: Required")).toBeVisible(); // cannot be scored without a reference
  await page.getByRole("navigation", { name: "Steps" }).getByRole("button", { name: "Business" }).click();
  await page.getByLabel("Loan or application reference").fill(ref);
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await page.getByRole("button", { name: "Run assessment" }).click();
  await expect(page).toHaveURL(/\/report\//);
  await expect(page.getByText(`ref ${ref}`)).toBeVisible();
  await expect(page.getByText("Probability of default, 12 months")).toBeVisible();
}

for (const kind of ["application", "behavioural"] as const) {
  test(`${kind}: score, decide, record the outcome, find it again`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const ref = `E2E-${kind}`;
    await runExample(page, kind, ref);

    const decision = kind === "application" ? "Refer to credit committee" : "Reduce exposure";
    await page.getByLabel("Your decision").selectOption({ label: decision });
    await page.getByRole("textbox", { name: /Reason for the override|^Note/ }).first().fill("End-to-end test reason");
    await page.getByRole("button", { name: "Save decision" }).click();
    await expect(page.getByRole("list", { name: "Recorded decisions" })).toContainText(decision);

    await page.getByRole("combobox", { name: "Status" }).selectOption({ label: "Never paid out" });
    await page.getByLabel("Date checked").fill(new Date(Date.now() - 86_400_000).toISOString().slice(0, 10));
    await page.getByRole("button", { name: "Save outcome" }).click();
    await expect(page.getByRole("list", { name: "Recorded outcomes" })).toContainText("Never paid out");
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${kind}.png`, fullPage: true });

    await page.goto(`/history?q=${ref.toLowerCase()}`);
    const row = page.getByRole("row", { name: new RegExp(ref) });
    await expect(row).toContainText(decision);
    await expect(row).toContainText("Never paid out");
    expect(errors).toEqual([]);
  });
}

test("every other page loads", async ({ page }) => {
  for (const [path, heading] of [["/", "Dashboard"], ["/macro", "Economic data"], ["/models", "Models"]]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  }
  await expect(page.getByText("Not enough outcomes to judge the model")).toHaveCount(2);
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/models.png`, fullPage: true });
});
