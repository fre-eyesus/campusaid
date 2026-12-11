import { BookOpenCheck, FileText, MessageSquareText, ShieldCheck } from "lucide-react";

import Link from "next/link";

import { Logo } from "@/components/logo";
import { SystemStatus } from "@/components/system-status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const features = [
  {
    icon: MessageSquareText,
    title: "Ask in plain English",
    description:
      "Ask about course registration, grading, or academic rules the way you would ask a person.",
  },
  {
    icon: BookOpenCheck,
    title: "Answers with sources",
    description:
      "Every answer comes from approved university documents and shows the page or section it came from.",
  },
  {
    icon: FileText,
    title: "Requests you can track",
    description:
      "Submit course-registration inquiries and transcript requests, and follow each one to completion.",
  },
  {
    icon: ShieldCheck,
    title: "Honest when unsure",
    description:
      "If the documents don't cover a question, CampusAid says so and points you to the right office.",
  },
];

export default function LandingPage() {
  return (
    <div className="flex min-h-full flex-1 flex-col">
      <header className="border-b bg-card">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-2 px-4 sm:px-6">
          <Logo />
          <nav aria-label="Account" className="ml-auto flex items-center gap-2">
            <Button asChild variant="ghost">
              <Link href="/login">Sign in</Link>
            </Button>
            <Button asChild>
              <Link href="/register">Create account</Link>
            </Button>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <section className="mx-auto w-full max-w-6xl px-4 py-16 sm:px-6 sm:py-24">
          <Badge variant="secondary" className="mb-6">
            University information &amp; student services
          </Badge>
          <h1 className="max-w-3xl text-4xl font-semibold text-balance sm:text-5xl">
            Official university answers, with the sources to prove it.
          </h1>
          <p className="mt-6 max-w-2xl text-lg text-pretty text-muted-foreground">
            CampusAid brings academic regulations, procedures, and student services into one place.
            Ask a question, see exactly where the answer comes from, and track your requests without
            visiting an office.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button asChild size="lg" className="h-11 px-5">
              <Link href="/register">Create a student account</Link>
            </Button>
            <Button asChild size="lg" variant="outline" className="h-11 px-5">
              <Link href="/login">Sign in</Link>
            </Button>
          </div>
        </section>

        <section aria-labelledby="features-heading" className="border-t bg-muted/40">
          <div className="mx-auto w-full max-w-6xl px-4 py-16 sm:px-6">
            <h2 id="features-heading" className="text-2xl font-semibold">
              What CampusAid does
            </h2>
            <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {features.map(({ icon: Icon, title, description }) => (
                <li key={title}>
                  <Card className="h-full">
                    <CardHeader>
                      <Icon className="mb-2 size-6 text-primary" aria-hidden />
                      <CardTitle className="text-base">{title}</CardTitle>
                      <CardDescription>{description}</CardDescription>
                    </CardHeader>
                  </Card>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </main>

      <footer className="border-t bg-card">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-3 px-4 py-6 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>CampusAid · University capstone project</p>
          <SystemStatus />
        </div>
      </footer>
    </div>
  );
}
