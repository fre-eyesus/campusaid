import { CircleAlert, CircleCheck } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";

export function FormError({ message }: { message?: string | null }) {
  if (!message) return null;
  return (
    <Alert variant="destructive" role="alert">
      <CircleAlert aria-hidden />
      <AlertDescription>{message}</AlertDescription>
    </Alert>
  );
}

export function FormSuccess({ message }: { message?: string | null }) {
  if (!message) return null;
  return (
    <Alert role="status" className="border-success/30 bg-success/5 text-foreground">
      <CircleCheck aria-hidden className="text-success" />
      <AlertDescription className="text-foreground">{message}</AlertDescription>
    </Alert>
  );
}
