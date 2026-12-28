import { expect, test } from "@playwright/test";

// Dev compiles each route on first visit; prod builds (CI) answer instantly.
const COMPILE = { timeout: 120_000 };

const ADMIN = { email: "admin@example.com", password: "e2e-password-1" };

async function signIn(page: import("@playwright/test").Page, password = ADMIN.password) {
  await page.goto("/login");
  await page.waitForLoadState("networkidle"); // form must be hydrated before we type
  await page.getByLabel("Username or email").fill(ADMIN.email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("protected pages send a signed-out visitor to login", async ({ page }) => {
  await page.goto("/pipelines");
  await expect(page).toHaveURL(/\/login\?next=%2Fpipelines/);
});

test("wrong password shows an error and stays on login", async ({ page }) => {
  await signIn(page, "wrong");
  await expect(page.getByText("Username or password is wrong")).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("sign in, create a pipeline, find it in the list, archive it, sign out", async ({ page }) => {
  const name = `orders_daily_${Date.now()}`;
  await signIn(page);
  await expect(page).toHaveURL(/\/dashboard$/, COMPILE);
  await expect(page.getByTestId("whoami")).toHaveText("E2E Admin");
  await page.goto("/pipelines");

  await page.getByRole("link", { name: "New pipeline" }).click();
  await page.getByLabel("Name", { exact: true }).fill(name);
  await page.getByLabel("Criticality").selectOption("P1");
  await page.getByLabel("Orchestrator (Airflow, dbt, ADF…)").fill("airflow");
  await page.getByRole("button", { name: "Create pipeline" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible(COMPILE);

  await page.getByRole("link", { name: "Pipelines", exact: true }).first().click();
  await page.getByPlaceholder("Search name").fill(name);
  await expect(page.getByRole("link", { name })).toBeVisible(COMPILE);

  await page.getByRole("link", { name }).click();
  await page.getByRole("button", { name: "Archive pipeline" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.getByText("Archived")).toBeVisible(COMPILE);

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);
  await page.goto("/pipelines");
  await expect(page).toHaveURL(/\/login/);
});

test("expired access cookie is refreshed silently", async ({ page, context }) => {
  await signIn(page);
  await expect(page).toHaveURL(/\/dashboard$/);
  await context.clearCookies({ name: "dp_access" });
  await page.goto("/pipelines");
  await expect(page.getByRole("heading", { name: "Pipelines" })).toBeVisible();
});
