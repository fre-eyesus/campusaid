import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { activeHref, navigationFor } from "@/components/layout/navigation";
import { notificationHref } from "@/components/layout/notifications";
import { ReplyForm } from "@/components/requests/reply-form";
import { RequestDetail } from "@/components/requests/request-detail";
import { StatusForm } from "@/components/requests/staff-actions";
import type { InquiryDetail, Notification, User } from "@/lib/types";

const user = (role: User["role"], fields: Partial<User> = {}): User => ({
  id: role,
  full_name: `${role} person`,
  email: `${role}@example.edu`,
  student_id: role === "student" ? "UGR/1/26" : null,
  role,
  department: null,
  is_active: true,
  can_manage_documents: false,
  last_login_at: null,
  created_at: "2026-12-25T10:00:00Z",
  ...fields,
});

function show(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

function stubApi(routes: Record<string, unknown>) {
  const calls: [string, RequestInit][] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init: RequestInit) => {
      calls.push([url, init]);
      const match = Object.keys(routes).find((path) => url.startsWith(`/api/v1${path}`));
      return Promise.resolve(new Response(JSON.stringify(match ? routes[match] : {})));
    }),
  );
  return calls;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const actor = { id: "staff", full_name: "Sara Staff", role: "staff" as const };
const inquiry: InquiryDetail = {
  id: "i1",
  title: "Prerequisites",
  category: "other",
  description: "A question",
  status: "waiting_for_student",
  attachment_filename: null,
  attachment_size_bytes: null,
  created_at: "2026-12-25T10:00:00Z",
  updated_at: "2026-12-25T10:00:00Z",
  responses: [],
  history: [
    {
      previous_status: "under_review",
      new_status: "waiting_for_student",
      note: "Which semester?",
      actor,
      created_at: "2026-12-25T11:00:00Z",
    },
  ],
};

describe("StatusForm", () => {
  it("offers only allowed statuses and insists on a note when rejecting", async () => {
    const calls = stubApi({});
    const onChanged = vi.fn();
    show(
      <StatusForm
        kind="inquiry"
        id="i1"
        allowed={["resolved", "rejected"]}
        onChanged={onChanged}
      />,
    );
    const select = screen.getByLabelText("Change status");
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Choose a status",
      "Resolved",
      "Rejected",
    ]);
    fireEvent.change(select, { target: { value: "rejected" } });
    const submit = screen.getByRole<HTMLButtonElement>("button", { name: "Update status" });
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Note to the student"), {
      target: { value: "Wrong office" },
    });
    fireEvent.click(submit);
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(calls[0][0]).toBe("/api/v1/inquiries/i1/status");
    expect(JSON.parse(String(calls[0][1].body))).toEqual({
      status: "rejected",
      note: "Wrong office",
    });
  });
});

describe("ReplyForm", () => {
  const props = { kind: "inquiry", id: "i1", needsReply: false, onSent: vi.fn() } as const;

  it("gives students a plain reply without staff options", async () => {
    const calls = stubApi({});
    show(<ReplyForm {...props} staff={false} closed={false} />);
    expect(screen.queryByRole("checkbox")).toBeNull();
    fireEvent.change(screen.getByLabelText("Reply"), { target: { value: "Next one" } });
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(JSON.parse(String(calls[0][1].body))).toEqual({ message: "Next one" });
  });

  it("makes every note on a closed request internal", async () => {
    const calls = stubApi({ "/documents": { items: [] } });
    show(<ReplyForm {...props} staff closed />);
    fireEvent.change(screen.getByLabelText("Internal note"), { target: { value: "Filed" } });
    fireEvent.click(screen.getByRole("button", { name: "Add note" }));
    await waitFor(() => expect(calls.at(-1)?.[0]).toContain("/responses"));
    expect(JSON.parse(String(calls.at(-1)?.[1].body)).is_internal).toBe(true);
  });
});

describe("RequestDetail", () => {
  it("tells the student what staff need", async () => {
    stubApi({ "/inquiries/i1": inquiry });
    show(<RequestDetail kind="inquiry" id="i1" user={user("student")} />);
    expect(await screen.findByText("Staff need something from you")).toBeTruthy();
    expect(screen.getAllByText("Which semester?")).toHaveLength(2); // notice and history
    expect(screen.getByLabelText("Send the requested information")).toBeTruthy();
    expect(screen.queryByLabelText("Change status")).toBeNull();
    expect(screen.queryByRole("link", { name: "Edit" })).toBeNull(); // review has started
  });

  it("explains a missing request without offering a retry", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "x" } }), {
            status: 404,
          }),
        ),
      ),
    );
    show(<RequestDetail kind="inquiry" id="nope" user={user("student")} />);
    expect(await screen.findByText("Not found")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });
});

describe("navigation", () => {
  const links = (u: User) => navigationFor(u).flatMap((g) => g.items.map((i) => i.href));

  it("shows each role only its own areas", () => {
    expect(links(user("student")).some((href) => href.startsWith("/admin"))).toBe(false);
    expect(links(user("student"))).not.toContain("/documents/manage");
    expect(links(user("staff"))).not.toContain("/documents/manage");
    expect(links(user("staff", { can_manage_documents: true }))).toContain("/documents/manage");
    expect(links(user("admin"))).toContain("/admin/users");
  });

  it("highlights one link, the most specific", () => {
    const groups = navigationFor(user("admin"));
    expect(activeHref(groups, "/documents/manage/123")).toBe("/documents/manage");
    expect(activeHref(groups, "/admin")).toBe("/admin");
    expect(activeHref(groups, "/admin/users")).toBe("/admin/users");
    expect(activeHref(groups, "/profile")).toBeUndefined();
  });

  it("links notifications to what they are about", () => {
    const about = (related_entity_type: string | null) =>
      notificationHref({ related_entity_type, related_entity_id: "9" } as Notification);
    expect(about("transcript")).toBe("/transcripts/9");
    expect(about("document")).toBe("/documents/manage/9");
    expect(about(null)).toBeNull();
  });
});
