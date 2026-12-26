import { expect, test, type Page } from "@playwright/test";

import { changeStatus, DEMO, main, openAs, PASSWORD, PHONE, unique } from "./helpers";

/** The three journeys of PRD §11.7, played together the way they happen in real life. */
test("a student gets help from the assistant and from staff", async ({ browser }) => {
  const inquiry = unique("Repeating Calculus");
  const name = unique("Selam");
  const code = name.split(" ")[1];
  let student: Page;

  await test.step("student registers on a phone", async () => {
    const context = await browser.newContext({ viewport: PHONE });
    student = await context.newPage();
    await student.goto("/");
    await student.getByRole("link", { name: "Create a student account" }).first().click();
    await student.getByLabel("Full name").fill(name);
    await student.getByLabel("Student ID").fill(`E2E/${code}`);
    await student.getByLabel("University email").fill(`${code}@example.edu`);
    await student.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await student.getByLabel("Confirm password").fill(PASSWORD);
    await student.getByRole("button", { name: "Create account" }).click();
    await expect(student.getByRole("heading", { name: "Welcome, Selam" })).toBeVisible();
  });

  await test.step("signs out and in again, and chooses a department", async () => {
    await student.getByRole("button", { name: "Account menu" }).click();
    await student.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(student).toHaveURL(/\/login/);
    await student.getByLabel("Email").fill(`${code}@example.edu`);
    await student.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await student.getByRole("button", { name: "Sign in" }).click();
    await main(student).getByRole("link", { name: "Choose your department" }).click();
    await main(student).getByLabel("Department").selectOption({ label: "Computer Science" });
    await main(student).getByRole("button", { name: "Save changes" }).click();
    await expect(student.getByText("Profile saved.")).toBeVisible();
  });

  await test.step("asks a question and opens the source", async () => {
    await student.getByRole("button", { name: "Open menu" }).click();
    await student.getByRole("link", { name: "AI assistant" }).click();
    await main(student).getByLabel("Your question").fill("How many days to appeal a course grade?");
    await main(student).getByRole("button", { name: "Send question" }).click();
    await expect(main(student).getByText(/within 14 days of its publication/)).toBeVisible();
    await main(student).getByRole("button", { name: "Show source 1" }).click();
    const source = student.getByRole("dialog");
    await expect(source.getByText("Section 5: Grade Appeals, page 3")).toBeVisible();
    await expect(source.getByText(/The appeal goes first to the instructor/)).toBeVisible();
    await student.keyboard.press("Escape");
  });

  await test.step("gets a clear refusal when the documents have no answer", async () => {
    await main(student).getByLabel("Your question").fill("Where is the swimming pool?");
    await student.keyboard.press("Enter");
    await expect(main(student).getByText("No verified answer")).toBeVisible();
  });

  await test.step("submits an inquiry with a double click, once", async () => {
    await student.goto("/inquiries/new");
    await main(student).getByLabel("Title").fill(inquiry);
    await main(student).getByLabel("Category").selectOption({ label: "Course repetition" });
    await main(student).getByLabel("Description").fill("I failed Calculus. What now?");
    await main(student)
      .getByLabel(/Supporting file/)
      .setInputFiles({
        name: "grades.pdf",
        mimeType: "application/pdf",
        buffer: Buffer.from("%PDF-1.4 test"),
      });
    await main(student).getByRole("button", { name: "Submit inquiry" }).dblclick();
    await expect(main(student).getByRole("heading", { name: inquiry })).toBeVisible();
    await student.goto("/inquiries");
    await expect(main(student).getByRole("link", { name: new RegExp(inquiry) })).toHaveCount(1);
  });

  await test.step("requests a transcript and corrects it", async () => {
    await student.goto("/transcripts/new");
    await main(student).getByLabel("Request type").selectOption({ label: "Official transcript" });
    await main(student).getByLabel("Academic programme").fill("BSc Physics");
    await main(student).getByLabel("Year of study").selectOption("2");
    await main(student).getByLabel("Purpose").fill("Scholarship");
    await main(student).getByRole("button", { name: "Submit request" }).click();
    await main(student).getByRole("link", { name: "Edit" }).click();
    await main(student).getByLabel("Year of study").selectOption("3");
    await main(student).getByRole("button", { name: "Save changes" }).click();
    await expect(main(student).getByText("BSc Physics, year 3")).toBeVisible();
  });

  const staff = await openAs(browser, DEMO.staff);

  await test.step("staff find the inquiry and ask for information", async () => {
    await staff.goto(`/inquiries?q=${code}`);
    await main(staff)
      .getByRole("link", { name: new RegExp(inquiry) })
      .click();
    const download = staff.waitForEvent("download");
    await main(staff)
      .getByRole("button", { name: /grades\.pdf/ })
      .click();
    expect((await download).suggestedFilename()).toBe("grades.pdf");

    await main(staff).getByLabel("Internal note, hidden").check();
    await main(staff).getByLabel("Internal note", { exact: true }).fill("STAFF-ONLY REMARK");
    await main(staff).getByRole("button", { name: "Add note" }).click();
    await expect(main(staff).getByText("STAFF-ONLY REMARK")).toBeVisible();

    await changeStatus(staff, "Under review");
    await changeStatus(staff, "Waiting for student", "Which semester was it?");
  });

  await test.step("student answers from the notification and sees no internal note", async () => {
    await student.goto("/notifications");
    await main(student)
      .getByRole("link", { name: /needs more information/ })
      .click();
    await expect(main(student).getByText("Staff need something from you")).toBeVisible();
    await expect(main(student).getByText("Which semester was it?").first()).toBeVisible();
    expect(await student.content()).not.toContain("STAFF-ONLY");
    await main(student).getByLabel("Send the requested information").fill("The first one.");
    await main(student).getByRole("button", { name: "Send reply" }).click();
    await expect(main(student).getByText("The first one.")).toBeVisible();
    await expect(main(student).getByText("Staff need something from you")).toBeHidden();
  });

  await test.step("staff answer with a linked document and resolve it", async () => {
    await staff.reload();
    await main(staff).getByLabel("Reply").fill("You must repeat the course.");
    await main(staff)
      .getByLabel(/Link an official document/)
      .selectOption({ label: "[SAMPLE] Course Registration Guide" });
    await main(staff).getByRole("button", { name: "Send reply" }).click();
    await expect(main(staff).getByText("You must repeat the course.")).toBeVisible();
    await changeStatus(staff, "Resolved");
  });

  await test.step("staff take the transcript request to completion", async () => {
    await staff.goto(`/transcripts?q=${code}`);
    await main(staff)
      .getByRole("link", { name: /Official transcript/ })
      .click();
    for (const status of ["Under review", "Approved", "Ready for collection", "Completed"]) {
      await changeStatus(staff, status);
    }
  });

  await test.step("student sees both results", async () => {
    await student.goto("/dashboard");
    await expect(main(student).getByText("You have no open requests.")).toBeVisible();
    await main(student)
      .getByRole("link", { name: new RegExp(inquiry) })
      .click();
    await expect(main(student).getByText("You must repeat the course.")).toBeVisible();
    await expect(main(student).getByText("[SAMPLE] Course Registration Guide")).toBeVisible();
  });
});

test("an administrator publishes a document and the assistant uses it", async ({ browser }) => {
  const title = unique("[TEST] Pool rules");
  const code = title.split(" ").at(-1);
  const admin = await openAs(browser, DEMO.admin);
  const student = await openAs(browser, DEMO.student);
  const question = `When is the ${code} swimming pool open?`;

  await test.step("upload, review, and approve", async () => {
    await admin.goto("/documents/manage/new");
    await main(admin)
      .getByLabel("File")
      .setInputFiles({
        name: "pool.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(
          `SAMPLE - NOT OFFICIAL POLICY\n\nArticle 1: Swimming Pool\n\nThe ${code} swimming pool is open on weekdays from noon.\n`,
        ),
      });
    await main(admin).getByLabel("Title").fill(title);
    await main(admin).getByLabel("Category").selectOption({ label: "Student services" });
    await main(admin).getByRole("button", { name: "Upload", exact: true }).click();
    // The page follows the background processing by itself.
    await expect(main(admin).getByText("Ready for review.")).toBeVisible({ timeout: 30_000 });
    await expect(main(admin).getByText(/open on weekdays from noon/)).toBeVisible();
  });

  await test.step("not used before approval", async () => {
    await student.goto("/assistant");
    await main(student).getByLabel("Your question").fill(question);
    await student.keyboard.press("Enter");
    await expect(main(student).getByText("No verified answer")).toBeVisible();
  });

  await test.step("used after approval", async () => {
    await main(admin).getByRole("button", { name: "Approve", exact: true }).click();
    await expect(main(admin).getByText("In force.")).toBeVisible();
    await student.goto("/assistant");
    await main(student).getByLabel("Your question").fill(question);
    await student.keyboard.press("Enter");
    await expect(main(student).getByText(/open on weekdays from noon/)).toBeVisible();
  });

  await test.step("old answers stay, marked, after the document is deleted", async () => {
    await main(admin).getByRole("button", { name: "Delete" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
    await expect(admin).toHaveURL(/\/documents\/manage$/);
    await student.reload();
    await expect(main(student).getByText(/no longer in force/)).toBeVisible();
  });

  await test.step("the activity log has it all", async () => {
    await admin.goto("/admin/activity?action=document.deleted");
    await expect(main(admin).getByText(new RegExp(String(code)))).toBeVisible();
  });
});

test("an administrator manages accounts and assigns requests", async ({ browser }) => {
  const admin = await openAs(browser, DEMO.admin);
  const name = unique("Temporary");

  await test.step("create an account; it can sign in", async () => {
    await admin.goto("/admin/users");
    await main(admin).getByRole("button", { name: "New staff account" }).click();
    const dialog = admin.getByRole("dialog");
    await dialog.getByLabel("Full name").fill(name);
    await dialog.getByLabel("Email").fill(`${name.split(" ")[1]}@example.edu`);
    await dialog.getByLabel("Temporary password", { exact: true }).fill(PASSWORD);
    await dialog.getByRole("button", { name: "Create account" }).click();
    await expect(dialog.getByText("Choose a department.")).toBeVisible();
    await dialog.getByLabel(/^Department/).selectOption({ label: "Computer Science" });
    await dialog.getByRole("button", { name: "Create account" }).click();
    await expect(dialog).toBeHidden();
  });

  const staff = await openAs(browser, `${name.split(" ")[1]}@example.edu`);

  await test.step("assign a request to them", async () => {
    await admin.goto("/inquiries?q=Changing");
    await main(admin)
      .getByRole("link", { name: /Changing my programme/ })
      .click();
    await main(admin)
      .getByLabel("Assigned to")
      .selectOption({ label: `${name} (Computer Science)` });
    await expect(admin.getByText("Assignment saved.")).toBeVisible();
    await staff.goto("/inquiries?assigned=me");
    await expect(main(staff).getByRole("link", { name: /Changing my programme/ })).toBeVisible();
  });

  await test.step("deactivate the account; access ends and the request is released", async () => {
    await admin.goto(`/admin/users?q=${name.split(" ")[1]}`);
    await main(admin)
      .getByRole("button", { name: `Deactivate ${name}` })
      .click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Deactivate" }).click();
    await expect(main(admin).getByRole("button", { name: `Activate ${name}` })).toBeVisible();
    await staff.goto("/inquiries");
    await expect(staff).toHaveURL(/\/login/);
    await admin.goto("/inquiries?q=Changing");
    await expect(
      main(admin)
        .getByText(/Unassigned/)
        .last(),
    ).toBeVisible();
  });
});
