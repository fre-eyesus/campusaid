import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

export type Stat = { label: string; value: number; href?: string; note?: string };

/** Figures side by side, each linking to the list it counts. */
export function Stats({ stats }: { stats: Stat[] }) {
  return (
    <ul className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border md:grid-cols-3">
      {stats.map(({ label, value, href, note }) => {
        const body = (
          <>
            <span className="block text-3xl font-semibold tabular-nums">{value}</span>
            <span className="mt-1 block text-sm font-medium">{label}</span>
            {note && <span className="block text-sm text-muted-foreground">{note}</span>}
          </>
        );
        return (
          <li key={label} className="bg-card">
            {href ? (
              <Link
                href={href}
                className="block h-full p-4 transition-colors hover:bg-accent/60 focus-visible:bg-accent focus-visible:outline-none"
              >
                {body}
              </Link>
            ) : (
              <div className="p-4">{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export function Section({
  title,
  action,
  children,
}: {
  title: string;
  action?: { href: string; label: string };
  children: ReactNode;
}) {
  return (
    <section className="mt-8">
      <div className="mb-3 flex items-baseline justify-between gap-4">
        <h2 className="text-xl font-semibold">{title}</h2>
        {action && (
          <Link
            href={action.href}
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            {action.label}
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

export function Shortcut({
  href,
  icon: Icon,
  title,
  children,
}: {
  href: string;
  icon: LucideIcon;
  title: string;
  children: string;
}) {
  return (
    <li>
      <Link
        href={href}
        className="flex h-full gap-4 rounded-lg border bg-card p-4 transition-colors hover:border-primary/40 hover:bg-accent/40 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
      >
        <Icon className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
        <span>
          <span className="block font-medium">{title}</span>
          <span className="mt-0.5 block text-sm text-muted-foreground">{children}</span>
        </span>
      </Link>
    </li>
  );
}
