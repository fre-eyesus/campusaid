"use client";

import { Search } from "lucide-react";
import { useEffect, useId, useState, type ComponentProps, type ReactNode } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

const SELECT_CLASS =
  "h-10 w-full min-w-0 rounded-lg border border-input bg-card px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 aria-invalid:border-destructive";

type Extra = { label: string; error?: string; hint?: ReactNode };

function Wrapper({
  id,
  label,
  error,
  hint,
  children,
}: Extra & { id: string; children: ReactNode }) {
  return (
    <div className="grid content-start gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && !error && (
        <p id={`${id}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-xs font-medium text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

const describedBy = (id: string, { error, hint }: { error?: string; hint?: ReactNode }) =>
  error ? `${id}-error` : hint ? `${id}-hint` : undefined;

export function TextareaField({
  label,
  error,
  hint,
  className,
  ...props
}: ComponentProps<typeof Textarea> & Extra) {
  const id = useId();
  return (
    <Wrapper id={id} label={label} error={error} hint={hint}>
      <Textarea
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, { error, hint })}
        className={cn("min-h-28", className)}
        {...props}
      />
    </Wrapper>
  );
}

/** A native select: it works with every keyboard, screen reader, and phone. */
export function SelectField({
  label,
  error,
  hint,
  children,
  className,
  ...props
}: ComponentProps<"select"> & Extra) {
  const id = useId();
  return (
    <Wrapper id={id} label={label} error={error} hint={hint}>
      <select
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, { error, hint })}
        className={cn(SELECT_CLASS, className)}
        {...props}
      >
        {children}
      </select>
    </Wrapper>
  );
}

export function FileField({
  label,
  error,
  hint,
  className,
  ...props
}: Omit<ComponentProps<"input">, "type"> & Extra) {
  const id = useId();
  return (
    <Wrapper id={id} label={label} error={error} hint={hint}>
      <Input
        id={id}
        type="file"
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, { error, hint })}
        className={cn("h-10 py-1.5 file:mr-3", className)}
        {...props}
      />
    </Wrapper>
  );
}

export function FilterSelect({
  label,
  value,
  onChange,
  options,
  all,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Readonly<Record<string, string>>;
  /** Text for "no filter"; leave out when a choice is always required. */
  all?: string;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className={cn(SELECT_CLASS, "w-auto max-w-full")}
    >
      {all && <option value="">{all}</option>}
      {Object.entries(options).map(([key, text]) => (
        <option key={key} value={key}>
          {text}
        </option>
      ))}
    </select>
  );
}

/** Search box that reports the text shortly after typing stops. */
export function SearchBox({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const [text, setText] = useState(value);
  useEffect(() => {
    if (text === value) return;
    const timer = setTimeout(() => onChange(text), 300);
    return () => clearTimeout(timer);
  }, [text, value, onChange]);

  return (
    <div className="relative min-w-0 flex-1 basis-56">
      <Search
        className="pointer-events-none absolute top-3 left-3 size-4 text-muted-foreground"
        aria-hidden
      />
      <Input
        type="search"
        aria-label={label}
        placeholder={label}
        value={text}
        maxLength={100}
        onChange={(event) => setText(event.target.value)}
        className="h-10 bg-card pl-9"
      />
    </div>
  );
}
