import { expect, test, type Page } from "@playwright/test";

const COMPILE = { timeout: 180_000 };
const ADMIN = { email: "admin@example.com", password: "e2e-password-1" };
// 1x1 transparent PNG
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");

async function signIn(page: Page) {
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Username or email").fill(ADMIN.email);
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/, COMPILE);
}

test("files attached on the log form are uploaded to storage and checked", async ({ page }) => {
  test.setTimeout(900_000);
  await signIn(page);
  const pl = await (await page.request.post("/api/v1/pipelines", { data: { name: `att-${Date.now()}` } })).json();

  await page.goto(`/incidents/new?pipeline_id=${pl.id}`);
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Error message").fill("relation stg.orders does not exist");
  await page.getByTestId("file-queue-input").setInputFiles([
    { name: "screenshot.png", mimeType: "image/png", buffer: PNG },
    { name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("not allowed") },
  ]);
  const list = page.getByTestId("file-queue");
  await expect(list.getByText("screenshot.png")).toBeVisible();
  await expect(list.getByText("Only PNG, JPEG, WebP, HEIC and PDF files.")).toBeVisible(); // rejected before upload
  await list.getByText("notes.txt").locator("..").getByRole("button", { name: "Remove" }).click();

  await page.getByRole("button", { name: "Log incident" }).click();
  await expect(page).toHaveURL(/\/incidents\/INC-\d+$/, COMPILE);

  await page.getByRole("tab", { name: /Attachments/ }).click();
  await expect(page.getByText("screenshot.png")).toBeVisible();
  // the worker's magic-byte check finishes: the file can be opened
  await expect(page.getByRole("button", { name: "Open file" })).toBeEnabled({ timeout: 90_000 });

  // Resolving takes evidence too: the file goes up before the incident is resolved.
  await page.getByRole("tab", { name: /Overview/ }).click();
  await page.getByRole("button", { name: "Start investigating" }).click();
  await expect(page.getByText("Investigating", { exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "Resolve incident" }).first().click();
  await page.getByLabel("Cause category").selectOption({ label: "schema change" });
  await page.getByLabel("Root cause").fill("Upstream renamed the staging table.");
  await page.getByLabel("Resolution steps").fill("1. Point the extract at the new table");
  await page.getByTestId("file-queue-input").setInputFiles({ name: "fixed-run.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByTestId("file-queue").getByText("fixed-run.png")).toBeVisible();
  await page.getByRole("button", { name: "Resolve incident" }).last().click();
  await expect(page.getByText("Resolved", { exact: true }).first()).toBeVisible();
  await page.getByRole("tab", { name: /Attachments/ }).click();
  await expect(page.getByText("fixed-run.png")).toBeVisible();
});
