import { expect, test, type Page } from "@playwright/test";

// Dev compiles each route on first visit; prod builds (CI) answer instantly.
const COMPILE = { timeout: 180_000 };
const ADMIN = { email: "admin@example.com", password: "e2e-password-1" };

async function signIn(page: Page) {
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Username or email").fill(ADMIN.email);
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/, COMPILE);
}

async function logIncident(page: Page, pipeline: string, error: string, opts: { linkAs?: string } = {}) {
  await page.goto("/incidents/new");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Pipeline").fill(pipeline);
  await page.getByRole("option", { name: pipeline }).click();
  await page.getByLabel("Error message").fill(error);
  await page.getByLabel("Failed at").blur();
  if (opts.linkAs) {
    // The Similar incidents panel finds the earlier failure and flags the exact repeat.
    const panel = page.getByRole("complementary", { name: "Similar incidents" });
    await expect(panel.getByText(opts.linkAs, { exact: true })).toBeVisible();
    await expect(panel.getByText("Exact match")).toBeVisible();
    // Other specs may have left similar incidents: link the one asked for.
    await panel.getByRole("listitem").filter({ hasText: "Exact match" }).getByRole("button", { name: "Link as recurrence" }).click();
    await expect(page.getByText(`linked as a recurrence of`)).toBeVisible();
  }
  await page.getByRole("button", { name: "Log incident" }).click();
  await expect(page).toHaveURL(/\/incidents\/INC-\d+$/, COMPILE);
  return new URL(page.url()).pathname.split("/").pop()!;
}

test("log, investigate, resolve (INC-6 enforced), then a repeat reuses the fix", async ({ page }) => {
  test.setTimeout(600_000);
  await signIn(page);
  const name = `orders_${Date.now()}`;
  const made = await page.request.post("/api/v1/pipelines", { data: { name, criticality: "P1" } });
  expect(made.ok()).toBeTruthy();

  // 1. Log in under a minute: pipeline + error message, title fills itself.
  const error = 'relation "stg.orders_20261220" does not exist (line 42)';
  const first = await logIncident(page, name, error);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
  await expect(page.getByText("Open", { exact: true }).first()).toBeVisible();

  // 2. Investigate.
  await page.getByRole("button", { name: "Start investigating" }).click();
  await expect(page.getByText("Investigating", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/^Acknowledged in/)).toBeVisible();

  // 3. Resolve is refused until root cause and resolution are written (INC-6).
  await page.getByRole("button", { name: "Resolve incident" }).first().click();
  await page.getByRole("button", { name: "Resolve incident" }).last().click();
  await expect(page.getByText("Required to resolve (INC-6)").first()).toBeVisible();
  await page.getByLabel("Cause category").selectOption({ label: "schema change" });
  await page.getByLabel("Root cause").fill("Upstream renamed the staging table.");
  await page.getByLabel("Resolution steps").fill("1. Point the extract at the new table\n2. Rerun the load stage");
  await page.getByRole("button", { name: "Resolve incident" }).last().click();
  await expect(page.getByText("Resolved", { exact: true }).first()).toBeVisible();

  // 4. The timeline recorded each step.
  await page.getByRole("tab", { name: "Timeline" }).click();
  await expect(page.getByText(/moved it from Open to Investigating/)).toBeVisible();
  await expect(page.getByText(/moved it from Investigating to Resolved/)).toBeVisible();

  // 5. The same failure again: link as recurrence, the earlier fix shows up, reuse it.
  const second = await logIncident(page, name, error.replace("20261220", "20261221").replace("42", "97"), { linkAs: first });
  await page.getByRole("tab", { name: "Linked" }).click();
  await expect(page.getByText("2 incidents in this family")).toBeVisible();
  await page.getByRole("tab", { name: "Root cause and fix" }).click();
  await expect(page.getByText(`Seen before as ${first}`)).toBeVisible();
  await page.getByRole("button", { name: "Reuse fix" }).click();
  await expect(page.getByText("Point the extract at the new table").first()).toBeVisible();
  expect(second).not.toBe(first);

  // 6. Both show in the list; search finds the root cause text.
  await page.goto("/incidents");
  await page.getByLabel("Status", { exact: true }).selectOption({ label: "Any status" });
  await page.getByLabel("Search incidents").fill("staging table");
  await expect(page.getByRole("link", { name: first })).toBeVisible(COMPILE);
});

test("an admin deletes a test incident, then its pipeline", async ({ page }) => {
  await signIn(page);
  const name = `oops_${Date.now()}`;
  const made = await page.request.post("/api/v1/pipelines", { data: { name } });
  const { slug } = await made.json();
  const key = await logIncident(page, name, "just testing");

  // The incident blocks the pipeline until it is gone.
  await page.goto(`/pipelines/${slug}`);
  await page.getByRole("button", { name: "Delete pipeline" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete pipeline" }).click();
  await expect(page.getByText("This pipeline has 1 incident. Delete incidents first.")).toBeVisible();

  await page.goto(`/incidents/${key}`);
  await page.getByRole("button", { name: "Delete incident" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete incident" }).click();
  await expect(page).toHaveURL(/\/incidents$/, COMPILE);
  await expect(page.getByText(key, { exact: true })).toHaveCount(0);

  await page.goto(`/pipelines/${slug}`);
  await page.getByRole("button", { name: "Delete pipeline" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete pipeline" }).click();
  await expect(page).toHaveURL(/\/pipelines$/, COMPILE);
  expect((await page.request.get(`/api/v1/pipelines/${slug}`)).status()).toBe(404);
});
