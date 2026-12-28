import { expect, request, test, type Page } from "@playwright/test";

const COMPILE = { timeout: 180_000 };
const ADMIN = { email: "admin@example.com", password: "e2e-password-1" };
const API = "http://localhost:8100";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Username or email").fill(ADMIN.email);
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/, COMPILE);
}

test("a colleague's Sev 1 reaches the lead's bell, the dashboard counts it, preferences mute it", async ({ page }) => {
  test.setTimeout(900_000);
  await signIn(page);

  // A monitor (a second person, own session) logs a Sev 1.
  const stamp = Date.now();
  const invite = await (await page.request.post("/api/v1/users/invite", { data: { email: `mon${stamp}@example.com`, full_name: "Mona Monitor", roles: ["monitor"] } })).json();
  const pl = await (await page.request.post("/api/v1/pipelines", { data: { name: `notif-${stamp}` } })).json();
  const mon = await request.newContext({ baseURL: API });
  expect((await mon.post("/api/v1/auth/login", { data: { email: invite.email, password: invite.temporary_password } })).ok()).toBeTruthy();
  expect((await mon.post("/api/v1/auth/password", { data: { current_password: invite.temporary_password, new_password: "mona-new-password-1" } })).ok()).toBeTruthy();
  const inc = await (await mon.post("/api/v1/incidents", { data: { pipeline_id: pl.id, title: "Orders load failed", severity: "sev1", failed_at: new Date(Date.now() - 600_000).toISOString(), error_message: "relation stg.orders does not exist" } })).json();
  expect(inc.key).toMatch(/^INC-/);

  // The worker delivers the event; the bell shows it (poll a few times: the relay runs every 5 s).
  await page.goto("/dashboard");
  await expect(page.getByTestId("open-sev1")).not.toHaveText("0", COMPILE);
  await expect(page.getByTestId("on-shift-card")).toBeVisible();
  await expect(async () => {
    await page.reload();
    await expect(page.getByTestId("unread")).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 90_000, intervals: [3_000] });

  await page.getByTestId("bell").click();
  await page.getByRole("button", { name: new RegExp(`Sev 1 incident ${inc.key}`) }).click();
  await expect(page).toHaveURL(new RegExp(`/incidents/${inc.key}$`), COMPILE);

  // Marked read on click; the full list keeps it, and the preference page lists the triggers.
  await page.goto("/notifications");
  await expect(page.getByTestId("notification-list").getByText(`Sev 1 incident ${inc.key}`)).toBeVisible(COMPILE);
  await page.getByLabel("A Sev 1 incident is logged").uncheck();
  await expect(page.getByLabel("A Sev 1 incident is logged")).not.toBeChecked();
  await page.reload();
  await expect(page.getByLabel("A Sev 1 incident is logged")).not.toBeChecked(); // persisted

  // Dashboard filters narrow the charts to one pipeline.
  await page.goto("/dashboard");
  await page.getByLabel("Pipeline", { exact: true }).selectOption({ label: pl.name });
  await expect(page.getByTestId("open-sev1")).toHaveText("1", COMPILE);
  await expect(page.getByTestId("open-sev2")).toHaveText("0");
});
