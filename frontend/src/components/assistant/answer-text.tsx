import { Fragment, type ReactNode } from "react";

/**
 * Renders an answer as text: paragraphs, simple lists, bold, and [S1] source markers.
 * Everything goes through React as plain text, so nothing in an answer can become HTML.
 */
export function AnswerText({
  text,
  onCite,
  labels,
}: {
  text: string;
  /** Source labels that exist, mapped to the number shown to the reader. */
  labels: ReadonlyMap<string, number>;
  onCite: (label: string) => void;
}) {
  const inline = (line: string): ReactNode[] =>
    line.split(/(\[S\d+\]|\*\*[^*]+\*\*)/).map((part, index) => {
      const label = /^\[(S\d+)\]$/.exec(part)?.[1];
      const number = label ? labels.get(label) : undefined;
      if (label && number) {
        return (
          <button
            key={index}
            type="button"
            onClick={() => onCite(label)}
            aria-label={`Show source ${number}`}
            className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded bg-primary/10 px-1 align-text-top text-xs font-semibold text-primary hover:bg-primary hover:text-primary-foreground focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
          >
            {number}
          </button>
        );
      }
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={index}>{part.slice(2, -2)}</strong>;
      }
      return <Fragment key={index}>{part}</Fragment>;
    });

  const blocks: { list: "ul" | "ol" | null; lines: string[] }[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const bullet = /^[-*•]\s+(.*)$/.exec(line);
    const numbered = /^\d{1,2}[.)]\s+(.*)$/.exec(line);
    const list = bullet ? "ul" : numbered ? "ol" : null;
    const last = blocks.at(-1);
    if (!line) blocks.push({ list: null, lines: [] });
    else if (last && last.list === list && last.lines.length > 0)
      last.lines.push(bullet?.[1] ?? numbered?.[1] ?? line);
    else blocks.push({ list, lines: [bullet?.[1] ?? numbered?.[1] ?? line] });
  }

  return (
    <div className="grid gap-3 leading-relaxed">
      {blocks
        .filter((block) => block.lines.length > 0)
        .map(({ list: List, lines }, index) =>
          List ? (
            <List
              key={index}
              className={`grid gap-1 pl-5 ${List === "ul" ? "list-disc" : "list-decimal"}`}
            >
              {lines.map((line, i) => (
                <li key={i}>{inline(line)}</li>
              ))}
            </List>
          ) : (
            <p key={index} className="break-words">
              {lines.map((line, i) => (
                <Fragment key={i}>
                  {i > 0 && <br />}
                  {inline(line)}
                </Fragment>
              ))}
            </p>
          ),
        )}
    </div>
  );
}
