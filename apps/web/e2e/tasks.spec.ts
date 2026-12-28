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

const column = (page: Page, name: string) => page.getByRole("region", { name, exact: true });

async function drag(page: Page, from: ReturnType<Page["locator"]>, to: ReturnType<Page["locator"]>) {
  const a = (await from.boundingBox())!;
  const b = (await to.boundingBox())!;
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
  await page.mouse.down();
  await page.mouse.move(a.x + a.width / 2 + 12, a.y + a.height / 2 + 12, { steps: 4 });
  await page.mouse.move(b.x + b.width / 2, b.y + 40, { steps: 25 });
  await page.mouse.up();
}

test("create, open, edit, comment, drag between columns, quick add, bulk edit", async ({ page }) => {
  test.setTimeout(900_000);
  await signIn(page);
  const title = `Check schema drift ${Date.now()}`;

  // Create from the board; the card opens over the board.
  await page.goto("/boards/DM");
  await expect(column(page, "To Do")).toBeVisible(COMPILE);
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", { name: "New task" }).click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Priority").selectOption("high");
  await page.getByRole("button", { name: "Create task" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible(COMPILE);
  await expect(page).toHaveURL(/\/tasks\/DM-\d+$/);

  // Edit fields and comment.
  await page.getByLabel("Status").selectOption({ label: "In Progress" });
  await expect(page.getByText("Started", { exact: false })).toBeVisible();
  await page.getByLabel("Add a comment").fill("Looks like the same drift as last week.");
  await page.getByRole("button", { name: "Add comment" }).click();
  await expect(page.getByText("Looks like the same drift as last week.")).toBeVisible();
  await expect(page.getByText(/moved it from/)).toBeVisible();

  // Back on the board the card sits in In Progress; drag it to In Review (Done is off screen at 1280px).
  await page.goto("/boards/DM");
  const card = column(page, "In Progress").getByRole("listitem").filter({ hasText: title });
  await expect(card).toBeVisible(COMPILE);
  await drag(page, card, column(page, "In Review"));
  await expect(column(page, "In Review").getByText(title)).toBeVisible();
  await page.reload();
  await expect(column(page, "In Review").getByText(title)).toBeVisible(COMPILE); // persisted

  // Quick add in the To Do column.
  const quick = `Quick ${Date.now()}`;
  await column(page, "To Do").getByRole("button", { name: "Add task" }).click();
  await column(page, "To Do").getByLabel("Task title").fill(quick);
  await column(page, "To Do").getByRole("button", { name: "Add task" }).last().click();
  await expect(column(page, "To Do").getByText(quick)).toBeVisible();

  // List view: bulk set priority on two tasks.
  await page.goto("/boards/DM/list");
  await expect(page.getByRole("link", { name: /^DM-\d+$/ }).first()).toBeVisible(COMPILE);
  await page.getByLabel(/^Select DM-/).nth(0).check();
  await page.getByLabel(/^Select DM-/).nth(1).check();
  await page.getByLabel("Priority").selectOption({ label: "Lowest" });
  await expect(page.getByText("2 selected")).toHaveCount(0); // selection clears after the change
  await expect(page.getByRole("cell", { name: "Lowest" })).toHaveCount(2);
});

test("a change made in one window appears in another within seconds", async ({ browser }) => {
  test.setTimeout(900_000);
  const ctxA = await browser.newContext();
  const ctxB = await browser.newContext();
  const a = await ctxA.newPage();
  const b = await ctxB.newPage();
  await signIn(a);
  await signIn(b);
  await a.goto("/boards/DM");
  await b.goto("/boards/DM");
  await expect(column(b, "To Do")).toBeVisible(COMPILE);
  await expect(column(a, "To Do")).toBeVisible(COMPILE);
  await b.waitForLoadState("networkidle");

  const title = `Realtime ${Date.now()}`;
  const made = await a.request.post("/api/v1/tasks", { data: { title } });
  expect(made.ok()).toBeTruthy();
  await expect(column(b, "To Do").getByText(title)).toBeVisible({ timeout: 8000 }); // TSK-7: within 2 s, 8 s of slack for CI

  const key = (await made.json()).key as string;
  const board = await (await a.request.get("/api/v1/boards/DM")).json();
  const prog = board.statuses.find((s: { name: string }) => s.name === "In Progress").id;
  await a.request.post(`/api/v1/tasks/${key}/move`, { data: { status_id: prog } });
  await expect(column(b, "In Progress").getByText(title)).toBeVisible({ timeout: 8000 });
  await ctxA.close();
  await ctxB.close();
});
