import { expect, test, type Page } from "@playwright/test";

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

test("edit stages, publish, see the diagram, export a PDF, pick the failed stage on an incident", async ({ page }) => {
  test.setTimeout(900_000);
  await signIn(page);
  const name = `docs-flow-${Date.now()}`;
  const pl = await (await page.request.post("/api/v1/pipelines", { data: { name } })).json();

  // Edit: purpose and two stages, the second after the first.
  await page.goto(`/pipelines/${pl.slug}/doc/edit`);
  await expect(page.getByRole("heading", { name: "Edit flow doc" })).toBeVisible(COMPILE);
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Purpose").fill("Loads yesterday's orders into the warehouse.");
  await page.getByRole("button", { name: "Add stage" }).click();
  await page.getByTestId("stage-0").getByLabel("Name", { exact: true }).fill("Extract orders");
  await page.getByRole("button", { name: "Add stage" }).click();
  await page.getByTestId("stage-1").getByLabel("Name", { exact: true }).fill("Load warehouse");
  await page.getByTestId("stage-1").getByLabel("Extract orders").check(); // runs after
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();
  await expect(page.getByRole("complementary", { name: "Preview" }).getByRole("heading", { name: /Extract orders/ })).toBeVisible();

  // A cycle is refused with the stages named, and nothing is lost.
  await page.getByTestId("stage-0").getByLabel("Load warehouse").check();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText(/must form a DAG/)).toBeVisible();
  await page.getByTestId("stage-0").getByLabel("Load warehouse").uncheck();

  // Publish: the read view draws the diagram, then version 1 is live.
  await page.goto(`/pipelines/${pl.slug}/doc`);
  await expect(page.getByTestId("flow-diagram").locator("svg")).toBeVisible(COMPILE);
  await page.getByLabel("What changed").fill("First published version");
  await page.getByRole("button", { name: "Publish v1" }).click();
  await expect(page.getByText("Published", { exact: true })).toBeVisible();

  // Export the published version as a PDF (the worker renders it).
  await page.getByLabel("Version").selectOption({ label: "v1: First published version" });
  await expect(page.getByRole("heading", { name: pl.name })).toBeVisible();
  const download = page.waitForEvent("download", { timeout: 120_000 });
  await page.getByRole("button", { name: "PDF" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/);

  // The incident form offers the stages of this pipeline.
  await page.goto(`/incidents/new?pipeline_id=${pl.id}`);
  await page.getByLabel("Failed stage (optional)").selectOption({ label: "Load warehouse" });
  await page.getByLabel("Error message").fill("relation stg.orders does not exist");
  await page.getByRole("button", { name: /^Log incident/ }).click();
  await expect(page.getByText("Load warehouse, in the pipeline doc")).toBeVisible(COMPILE);
});
