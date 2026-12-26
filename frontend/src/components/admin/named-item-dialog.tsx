"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormError } from "@/components/form-error";
import { FormField } from "@/components/form-field";
import { TextareaField } from "@/components/shared/fields";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { api } from "@/lib/api";
import { applyServerErrors } from "@/lib/form-errors";
import { namedItemSchema, type NamedItemValues } from "@/lib/validation";

type Item = { id: string; name: string; description: string | null };

/** Create or edit something with a name and a description (departments, request types). */
export function NamedItemDialog({
  endpoint,
  noun,
  item,
  children,
}: {
  endpoint: string;
  noun: string;
  item?: Item;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{item ? `Edit ${noun}` : `New ${noun}`}</DialogTitle>
          <DialogDescription className="sr-only">Name and description</DialogDescription>
        </DialogHeader>
        <ItemForm endpoint={endpoint} item={item} onDone={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}

function ItemForm({
  endpoint,
  item,
  onDone,
}: {
  endpoint: string;
  item?: Item;
  onDone: () => void;
}) {
  const client = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<NamedItemValues>({
    resolver: zodResolver(namedItemSchema),
    defaultValues: { name: item?.name ?? "", description: item?.description ?? "" },
  });
  const onSubmit = handleSubmit(async ({ name, description }) => {
    setFormError(null);
    const body = { name, description: description || null };
    try {
      if (item) await api.patch(`${endpoint}/${item.id}`, body);
      else await api.post(endpoint, body);
      toast.success("Saved.");
      void client.invalidateQueries();
      onDone();
    } catch (error) {
      setFormError(applyServerErrors(error, setError, ["name", "description"]));
    }
  });
  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-4">
      <FormError message={formError} />
      <FormField label="Name" error={errors.name?.message} {...register("name")} />
      <TextareaField
        label="Description (optional)"
        className="min-h-20"
        error={errors.description?.message}
        {...register("description")}
      />
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Saving…" : "Save"}
        </Button>
      </DialogFooter>
    </form>
  );
}
