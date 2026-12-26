import { expect, type Browser, type Locator, type Page } from "@playwright/test";

export const PASSWORD = process.env.E2E_PASSWORD ?? "";
export const DEMO = {
  admin: "admin.demo@example.edu",
  staff: "staff.cs.demo@example.edu",
  otherStaff: "staff.ee.demo@example.edu",
  student: "student1.demo@example.edu",
} as const;

export const PHONE = { width: 390, height: 800 };
export const DESKTOP = { width: 1280, height: 900 };

/** Text that is different in every run, so tests don't find each other's data. */
export const unique = (text: string) => `${text} ${Math.random().toString(36).slice(2, 8)}`;

export async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible();
}

/** A page with its own session, failing the test on script errors. */
export async function openAs(browser: Browser, email: string, viewport = DESKTOP) {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  page.on("pageerror", (error) => {
    throw error;
  });
  await signIn(page, email);
  return page;
}

/**
 * The page content the user can see. Next.js keeps earlier pages in the document, hidden, so
 * without this filter a locator would also find their forms and links.
 */
export function main(page: Page) {
  const root = page.locator("main");
  const visible = { visible: true };
  return {
    getByLabel: (...args: Parameters<Locator["getByLabel"]>) =>
      root.getByLabel(...args).filter(visible),
    getByRole: (...args: Parameters<Locator["getByRole"]>) =>
      root.getByRole(...args).filter(visible),
    getByText: (...args: Parameters<Locator["getByText"]>) =>
      root.getByText(...args).filter(visible),
    locator: (selector: string) => root.locator(selector).filter(visible),
  };
}

export async function changeStatus(page: Page, status: string, note?: string) {
  await main(page).getByLabel("Change status").selectOption({ label: status });
  if (note)
    await main(page)
      .getByLabel(/^Note to the student/)
      .fill(note);
  await main(page).getByRole("button", { name: "Update status" }).click();
  await expect(page.getByText(`Status changed to ${status}.`)).toBeVisible();
}
