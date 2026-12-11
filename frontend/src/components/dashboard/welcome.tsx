import { Building2, IdCard, Mail, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ROLE_LABELS, type User } from "@/lib/types";

function Detail({ icon, label, value }: { icon: ReactNode; label: string; value: ReactNode }) {
  return (
    <div className="flex items-start gap-3">
      <span className="mt-0.5 text-muted-foreground">{icon}</span>
      <div className="min-w-0">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="truncate text-sm font-medium">{value}</dd>
      </div>
    </div>
  );
}

/** Role home page. Feature sections (assistant, requests, admin tools) arrive in later phases. */
export function Welcome({ user, intro }: { user: User; intro: string }) {
  const firstName = user.full_name.split(" ")[0];
  return (
    <div className="grid gap-8">
      <section>
        <Badge variant="secondary" className="mb-3">
          {ROLE_LABELS[user.role]}
        </Badge>
        <h1 className="text-3xl font-semibold">Welcome, {firstName}</h1>
        <p className="mt-2 max-w-2xl text-muted-foreground">{intro}</p>
      </section>
      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>
            <h2 className="text-lg font-semibold">Your account</h2>
          </CardTitle>
          <CardDescription>Details CampusAid uses to route your requests.</CardDescription>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-4 sm:grid-cols-2">
            <Detail icon={<Mail className="size-4" />} label="Email" value={user.email} />
            {user.student_id && (
              <Detail
                icon={<IdCard className="size-4" />}
                label="Student ID"
                value={user.student_id}
              />
            )}
            <Detail
              icon={<Building2 className="size-4" />}
              label="Department"
              value={user.department?.name ?? "Not set"}
            />
            <Detail
              icon={<ShieldCheck className="size-4" />}
              label="Role"
              value={ROLE_LABELS[user.role]}
            />
          </dl>
        </CardContent>
      </Card>
    </div>
  );
}
