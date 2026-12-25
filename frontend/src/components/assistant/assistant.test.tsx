import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { withoutRepeats } from "@/components/assistant/assistant";
import { Answer } from "@/components/assistant/message";
import type { ChatMessage, Citation } from "@/lib/types";

vi.mock("next/navigation", () => ({ useRouter: vi.fn(), useSearchParams: vi.fn() }));
afterEach(cleanup);

const citation = (label: string, fields: Partial<Citation> = {}): Citation => ({
  label,
  document_id: label,
  chunk_id: label,
  document_title: `Document ${label}`,
  page_number: 3,
  section_title: "Section 5",
  excerpt: "Text",
  is_current: true,
  ...fields,
});

const message = (fields: Partial<ChatMessage> = {}): ChatMessage => ({
  id: "m",
  role: "assistant",
  content: "Within 14 days [S3]. See also [S1].",
  is_refusal: false,
  conflict: false,
  citations: [citation("S3"), citation("S1")],
  created_at: "2026-12-25T10:00:00Z",
  ...fields,
});

describe("Answer", () => {
  it("numbers sources in order and opens the right one", () => {
    const onCite = vi.fn();
    render(<Answer message={message()} onCite={onCite} />);
    fireEvent.click(screen.getByRole("button", { name: "Show source 2" }));
    expect(onCite.mock.calls[0][0].label).toBe("S1");
    fireEvent.click(within(screen.getByRole("list")).getAllByRole("button")[0]);
    expect(onCite.mock.calls[1][0].label).toBe("S3");
    expect(screen.queryByText(/\[S/)).toBeNull();
    expect(screen.getAllByText(/Section 5, page 3/)).toHaveLength(2);
  });

  it("never turns an answer into HTML", () => {
    const content = '<img src=x onerror="alert(1)"> **<b>bold</b>** [S9]';
    const { container } = render(
      <Answer message={message({ content, citations: [] })} onCite={vi.fn()} />,
    );
    expect(container.querySelector("img, b")).toBeNull();
    expect(container.textContent).toContain("<img src=x");
    expect(container.textContent).toContain("[S9]"); // not a known source, so not a button
  });

  it("renders lists", () => {
    render(
      <Answer
        message={message({ content: "You need:\n- An ID\n- A form\n\n1. First\n2. Second" })}
        onCite={vi.fn()}
      />,
    );
    const items = screen.getAllByRole("listitem").map((item) => item.textContent);
    expect(items.slice(0, 4)).toEqual(["An ID", "A form", "First", "Second"]);
  });

  it("marks refusals, conflicts, and outdated sources in words", () => {
    const { rerender } = render(
      <Answer
        message={message({ is_refusal: true, content: "I couldn't find it.", citations: [] })}
        onCite={vi.fn()}
      />,
    );
    expect(screen.getByText("No verified answer")).toBeTruthy();
    rerender(
      <Answer
        message={message({ conflict: true, citations: [citation("S1", { is_current: false })] })}
        onCite={vi.fn()}
      />,
    );
    expect(screen.getByText(/official documents disagree/)).toBeTruthy();
    expect(screen.getByText(/no longer in force/)).toBeTruthy();
  });
});

describe("withoutRepeats", () => {
  it("shows a retried question once", () => {
    const ask = (id: string, content: string) => message({ id, role: "user", content });
    const list = [ask("1", "A"), ask("2", "A"), message({ id: "3" }), ask("4", "A"), ask("5", "B")];
    expect(withoutRepeats(list).map((m) => m.id)).toEqual(["2", "3", "4", "5"]);
  });
});
