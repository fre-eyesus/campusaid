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

const steps = [
  ["It searches the official documents", "Only regulations and guides approved by the university."],
  ["It answers from what it finds", "In plain language, without adding anything of its own."],
  ["It shows you the source", "Open the exact passage, with its section and page."],
] as const;

const services = [
  [
    "Course-registration inquiries",
    "Ask about eligibility, prerequisites, credit hours, withdrawal, or repeating a course. Staff in your department reply, and you can see every step.",
  ],
  [
    "Transcript requests",
    "Request an official or unofficial transcript and get a notification when it's approved and when it's ready to collect.",
  ],
] as const;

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
            <Button asChild className="hidden sm:inline-flex">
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

        <section
          aria-labelledby="assistant-heading"
          className="mx-auto grid w-full max-w-6xl items-center gap-10 px-4 py-16 sm:px-6 lg:grid-cols-2"
        >
          <div>
            <h2 id="assistant-heading" className="text-2xl font-semibold text-balance sm:text-3xl">
              How the assistant answers
            </h2>
            <ol className="mt-6 grid gap-5">
              {steps.map(([title, text], index) => (
                <li key={title} className="flex gap-4">
                  <span
                    aria-hidden
                    className="grid size-8 shrink-0 place-items-center rounded-full bg-primary text-sm font-semibold text-primary-foreground"
                  >
                    {index + 1}
                  </span>
                  <div>
                    <h3 className="font-sans font-medium">{title}</h3>
                    <p className="mt-0.5 text-muted-foreground">{text}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
          <figure className="rounded-xl border bg-card p-5 shadow-sm">
            <figcaption className="mb-4 text-sm text-muted-foreground">
              Example, using a fictional document
            </figcaption>
            <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2.5 text-primary-foreground">
              How long do I have to appeal a grade?
            </p>
            <div className="mt-4 rounded-lg border">
              <p className="p-4">
                You can appeal a course grade within 14 days of its publication.{" "}
                <span className="rounded bg-primary/10 px-1.5 text-xs font-semibold text-primary">
                  1
                </span>
              </p>
              <p className="border-t bg-muted/40 px-4 py-3 text-sm">
                <span className="font-semibold text-primary">1</span>{" "}
                <span className="font-medium">Sample Grading Policy</span>
                <span className="text-muted-foreground"> · Section 5: Grade Appeals, page 3</span>
              </p>
            </div>
          </figure>
        </section>

        <section aria-labelledby="services-heading" className="border-t bg-muted/40">
          <div className="mx-auto w-full max-w-6xl px-4 py-16 sm:px-6">
            <h2 id="services-heading" className="text-2xl font-semibold sm:text-3xl">
              Student services
            </h2>
            <div className="mt-8 grid gap-8 md:grid-cols-2">
              {services.map(([title, text]) => (
                <div key={title} className="border-l-2 border-primary pl-5">
                  <h3 className="text-xl font-semibold">{title}</h3>
                  <p className="mt-2 text-muted-foreground">{text}</p>
                </div>
              ))}
            </div>
            <Button asChild size="lg" className="mt-10 h-11 px-5">
              <Link href="/register">Create a student account</Link>
            </Button>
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
