import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { DEMO, main, signIn, unique } from "./helpers";

const WIDTHS = [360, 768, 1024, 1440];
const PAGES = {
  visitor: ["/", "/login", "/register", "/forgot-password"],
  student: [
    "/dashboard",
    "/assistant",
    "/inquiries",
    "/inquiries/new",
    "/transcripts",
    "/transcripts/new",
    "/documents",
    "/notifications",
    "/profile",
  ],
  staff: ["/staff", "/assistant", "/inquiries", "/transcripts", "/documents/manage"],
  admin: [
    "/admin",
    "/admin/users",
    "/admin/departments",
    "/admin/activity",
    "/admin/settings",
    "/documents/manage",
    "/documents/manage/new",
    "/inquiries",
    "/transcripts",
  ],
} as const;

/** The first detail page linked from a list. */
async function firstDetail(page: Page, list: string) {
  await page.goto(list);
  const link = main(page).locator(`a[href^="${list}/"]:not([href$="/new"])`).first();
  await expect(link).toBeVisible();
  return (await link.getAttribute("href"))!;
}

for (const [role, paths] of Object.entries(PAGES)) {
  test(`${role} pages fit every screen, are accessible, and have no errors`, async ({ page }) => {
    test.setTimeout(150_000);
    const problems: string[] = [];
    page.on("console", (m) => m.type() === "error" && problems.push(`${page.url()}: ${m.text()}`));
    page.on("pageerror", (error) => problems.push(`${page.url()}: ${error.message}`));
    const all: string[] = [...paths];
    if (role !== "visitor") {
      await signIn(page, DEMO[role as keyof typeof DEMO]);
      all.push(await firstDetail(page, "/inquiries"), await firstDetail(page, "/transcripts"));
      if (role === "admin") all.push(await firstDetail(page, "/documents/manage"));
    }
    for (const path of all) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      expect(new URL(page.url()).pathname, "not redirected").toBe(path);
      await expect(page.locator("h1:visible")).toHaveCount(1);
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 900 });
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        expect.soft(overflow, `${path} at ${width}px`).toBe(0);
        if (width === WIDTHS[0] || width === WIDTHS.at(-1)) {
          const { violations } = await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"])
            .analyze();
          const found = violations.map((v) => `${v.id}: ${v.nodes[0].html.slice(0, 120)}`);
          expect.soft(found, `${path} at ${width}px`).toEqual([]);
        }
      }
    }
    expect(problems).toEqual([]);
  });
}

test("people can't open pages of other roles or other people's requests", async ({ browser }) => {
  const [student, staff, visitor] = await Promise.all(
    [DEMO.student, DEMO.otherStaff, null].map(async (email) => {
      const page = await (await browser.newContext()).newPage();
      if (email) await signIn(page, email);
      return page;
    }),
  );
  await student.goto("/admin/users");
  await expect(student).toHaveURL(/\/dashboard$/);
  await student.goto("/documents/manage");
  await expect(student).toHaveURL(/\/dashboard$/);
  await staff.goto("/admin/activity");
  await expect(staff).toHaveURL(/\/staff$/);
  await staff.goto("/documents/manage");
  await expect(main(staff).getByText(/don't have access to document management/)).toBeVisible();

  const request = await firstDetail(student, "/inquiries");
  await staff.goto(request);
  await expect(main(staff).getByText("Not found")).toBeVisible();
  await visitor.goto(request);
  await expect(visitor).toHaveURL(`/login?next=${encodeURIComponent(request)}`);
});

test("nothing typed or shown stays behind after signing out", async ({ page }) => {
  const draft = unique("private draft");
  await signIn(page, DEMO.student);
  const passwordKept = () =>
    page.evaluate(() =>
      [...document.querySelectorAll<HTMLInputElement>("input[autocomplete=current-password]")].some(
        (input) => input.value !== "",
      ),
    );
  expect(await passwordKept()).toBe(false);
  const menu = page.getByRole("navigation", { name: "Main" });
  await menu.getByRole("link", { name: "AI assistant" }).click();
  await main(page).getByLabel("Your question").fill(draft);
  await menu.getByRole("link", { name: "Course inquiries" }).click();
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.waitForLoadState("networkidle");
  const kept = await page.evaluate(
    (text) => [...document.querySelectorAll("textarea")].some((t) => t.value.includes(text)),
    draft,
  );
  expect(kept).toBe(false);
  await page.goBack();
  await expect(page).toHaveURL(/\/login/);
});

test("two inquiries in a row are both saved", async ({ page }) => {
  // Regression: the form page is kept alive, and once reused its one-time key.
  await signIn(page, DEMO.student);
  const titles = [unique("First"), unique("Second")];
  for (const title of titles) {
    await page.getByRole("navigation", { name: "Main" }).getByText("Course inquiries").click();
    await main(page).getByRole("link", { name: "New inquiry" }).click();
    await expect(main(page).getByLabel("Title")).toHaveValue("");
    await main(page).getByLabel("Title").fill(title);
    await main(page).getByLabel("Category").selectOption({ label: "Other" });
    await main(page).getByLabel("Description").fill("Test");
    await main(page).getByRole("button", { name: "Submit inquiry" }).click();
    await expect(main(page).getByRole("heading", { name: title })).toBeVisible();
  }
});

test("several tabs can renew the session at the same time", async ({ browser }) => {
  // Regression: the second renewal looked like a stolen token and ended every session.
  const context = await browser.newContext();
  const first = await context.newPage();
  await signIn(first, DEMO.student);
  const tabs = [first, await context.newPage(), await context.newPage()];
  await context.clearCookies({ name: "ca_access" }); // as after 15 minutes
  // A slow connection, so the renewals overlap.
  await context.route("**/auth/refresh", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 700));
    await route.continue();
  });
  await Promise.all(tabs.map((tab) => tab.goto("/inquiries")));
  for (const tab of tabs) {
    await expect(main(tab).getByRole("heading", { name: "Course inquiries" })).toBeVisible();
  }
  await first.reload();
  await expect(main(first).getByRole("heading", { name: "Course inquiries" })).toBeVisible();
});
