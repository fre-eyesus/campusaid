"use client";

import { useQuery } from "@tanstack/react-query";
import { Building2, Plus } from "lucide-react";

import { NamedItemDialog } from "@/components/admin/named-item-dialog";
import { useAction } from "@/components/admin/use-action";
import { RequireAuth } from "@/components/layout/require-auth";
import { ConfirmButton } from "@/components/shared/confirm-button";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { Department } from "@/lib/types";

const ENDPOINT = "/admin/departments";

export default function DepartmentsPage() {
  return <RequireAuth roles={["admin"]}>{() => <DepartmentList />}</RequireAuth>;
}

function DepartmentList() {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["departments"],
    queryFn: () => api.get<Department[]>("/departments"),
  });
  const remove = useAction((id: string) => api.delete(`${ENDPOINT}/${id}`), "Department deleted.");
  return (
    <>
      <PageHeader
        title="Departments"
        description="Requests go to the staff of the student's department."
        actions={
          <NamedItemDialog endpoint={ENDPOINT} noun="department">
            <Button size="lg">
              <Plus aria-hidden /> New department
            </Button>
          </NamedItemDialog>
        }
      />
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.length === 0 ? (
        <EmptyState icon={Building2} title="No departments yet">
          Add one before creating staff accounts.
        </EmptyState>
      ) : (
        <ul className="divide-y rounded-lg border bg-card">
          {data.map((department) => (
            <li
              key={department.id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3.5"
            >
              <div className="min-w-0">
                <p className="font-medium break-words">{department.name}</p>
                {department.description && (
                  <p className="text-sm break-words text-muted-foreground">
                    {department.description}
                  </p>
                )}
              </div>
              <div className="flex gap-2">
                <NamedItemDialog endpoint={ENDPOINT} noun="department" item={department}>
                  <Button variant="outline" aria-label={`Edit ${department.name}`}>
                    Edit
                  </Button>
                </NamedItemDialog>
                <ConfirmButton
                  variant="outline"
                  aria-label={`Delete ${department.name}`}
                  title={`Delete ${department.name}?`}
                  description="Only a department without users or requests can be deleted."
                  confirmLabel="Delete"
                  destructive
                  onConfirm={() => remove.mutate(department.id)}
                >
                  Delete
                </ConfirmButton>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
