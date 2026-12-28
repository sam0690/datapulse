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

test("roster, write a handover, submit, accept", async ({ page }) => {
  test.setTimeout(900_000);
  await signIn(page);

  // Roster set-up through the API: admin is primary now and on the next shift, so one login covers both sides.
  const me = await (await page.request.get("/api/v1/auth/me")).json();
  const [cur] = await (await page.request.get("/api/v1/shifts/current")).json();
  const from = new Date(cur.ends_at);
  const nextList = await (await page.request.get(`/api/v1/shifts?from=${from.toISOString()}&to=${new Date(from.getTime() + 3600_000).toISOString()}`)).json();
  const next = nextList.find((s: { starts_at: string }) => s.starts_at === cur.ends_at);
  for (const s of [cur, next]) {
    const r = await page.request.put(`/api/v1/shifts/${s.id}/assignments`, { data: { user_ids: [me.id], primary_id: me.id } });
    expect(r.ok()).toBeTruthy();
  }

  // The header chip and the roster show it.
  await page.goto("/shifts");
  await expect(page.getByTestId("roster")).toBeVisible(COMPILE);
  await expect(page.getByTestId("on-shift")).toContainText(cur.name);
  await expect(page.getByTestId("roster").getByText("E2E Admin").first()).toBeVisible();

  // Write: the shift I am primary on offers a draft pre-filled from live data.
  await page.goto("/handovers");
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", { name: new RegExp(`^${cur.name}`) }).click();
  await expect(page.getByRole("heading", { name: /^HO-/ })).toBeVisible(COMPILE);
  await expect(page.getByText("Draft", { exact: true })).toBeVisible();
  await page.getByLabel("Summary").fill("Quiet shift, nothing burning.");
  await page.getByLabel("Risks and things to watch").fill("Nightly load may run long.");
  await page.getByRole("button", { name: "Submit handover" }).click();
  await expect(page.getByText("Submitted", { exact: true })).toBeVisible();

  // Review and accept as the incoming primary. Afterwards it is frozen.
  await page.getByRole("button", { name: /^Accept and take over/ }).click();
  await expect(page.getByText("Acknowledged", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Submit handover" })).toHaveCount(0);
  await expect(page.getByText("Quiet shift, nothing burning.")).toBeVisible();

  // History search finds it.
  await page.goto("/handovers");
  await page.getByLabel("Search notes and risks").fill("burning");
  await expect(page.getByTestId("handover-list").getByText(/^HO-/)).toBeVisible();
});
