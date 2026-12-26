"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus, Users } from "lucide-react";

import { useAction } from "@/components/admin/use-action";
import { UserDialog } from "@/components/admin/user-dialog";
import { RequireAuth } from "@/components/layout/require-auth";
import { ConfirmButton } from "@/components/shared/confirm-button";
import { FilterSelect, SearchBox } from "@/components/shared/fields";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { formatDate, toQuery } from "@/lib/format";
import { ROLE_LABELS, type Department, type Page, type User } from "@/lib/types";
import { useFilters } from "@/lib/use-filters";

export default function UsersPage() {
  return <RequireAuth roles={["admin"]}>{(viewer) => <UserList viewer={viewer} />}</RequireAuth>;
}

function UserList({ viewer }: { viewer: User }) {
  const filters = useFilters();
  const [q, role, active] = ["q", "role", "active"].map(filters.get);
  const query = toQuery({ page: filters.page, q, role, is_active: active });
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["users", query],
    queryFn: () => api.get<Page<User>>(`/admin/users${query}`),
    placeholderData: keepPreviousData,
  });
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: () => api.get<Department[]>("/departments"),
  });
  const setActive = useAction(
    ({ id, is_active }: { id: string; is_active: boolean }) =>
      api.patch(`/admin/users/${id}/status`, { is_active }),
    "Account updated.",
  );

  return (
    <>
      <PageHeader
        title="Users and staff"
        actions={
          <UserDialog departments={departments.data ?? []}>
            <Button size="lg">
              <Plus aria-hidden /> New staff account
            </Button>
          </UserDialog>
        }
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox
          label="Search name, email, or student ID"
          value={q}
          onChange={(value) => filters.set({ q: value })}
        />
        <FilterSelect
          label="Role"
          all="All roles"
          value={role}
          options={ROLE_LABELS}
          onChange={(value) => filters.set({ role: value })}
        />
        <FilterSelect
          label="Account status"
          all="Active and inactive"
          value={active}
          options={{ true: "Active", false: "Inactive" }}
          onChange={(value) => filters.set({ active: value })}
        />
      </div>
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.items.length === 0 ? (
        <EmptyState icon={Users} title="No accounts match" />
      ) : (
        <>
          <ul className="divide-y rounded-lg border bg-card">
            {data.items.map((user) => (
              <li
                key={user.id}
                className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3.5"
              >
                <div className="min-w-0">
                  <p className="font-medium break-words">
                    {user.full_name}
                    {user.id === viewer.id && " (you)"}
                    {!user.is_active && (
                      <span className="ml-2 rounded border px-1.5 py-0.5 text-xs font-medium text-muted-foreground">
                        Inactive
                      </span>
                    )}
                  </p>
                  <p className="text-sm break-words text-muted-foreground">
                    {user.email}
                    {user.student_id && ` · ${user.student_id}`}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {ROLE_LABELS[user.role]}
                    {user.department && ` · ${user.department.name}`}
                    {user.can_manage_documents && " · Manages documents"}
                    {" · "}
                    {user.last_login_at
                      ? `Last signed in ${formatDate(user.last_login_at)}`
                      : "Never signed in"}
                  </p>
                </div>
                <div className="flex gap-2">
                  <UserDialog
                    user={user}
                    isSelf={user.id === viewer.id}
                    departments={departments.data ?? []}
                  >
                    <Button variant="outline" aria-label={`Edit ${user.full_name}`}>
                      Edit
                    </Button>
                  </UserDialog>
                  {user.id !== viewer.id &&
                    (user.is_active ? (
                      <ConfirmButton
                        variant="outline"
                        aria-label={`Deactivate ${user.full_name}`}
                        title={`Deactivate ${user.full_name}?`}
                        description={
                          user.role === "staff"
                            ? "They'll be signed out at once and can't sign in again. Their open requests return to the department."
                            : "They'll be signed out at once and can't sign in again until you reactivate the account."
                        }
                        confirmLabel="Deactivate"
                        destructive
                        onConfirm={() => setActive.mutate({ id: user.id, is_active: false })}
                      >
                        Deactivate
                      </ConfirmButton>
                    ) : (
                      <Button
                        variant="outline"
                        aria-label={`Activate ${user.full_name}`}
                        disabled={setActive.isPending}
                        onClick={() => setActive.mutate({ id: user.id, is_active: true })}
                      >
                        Activate
                      </Button>
                    ))}
                </div>
              </li>
            ))}
          </ul>
          <Pagination
            page={data.page}
            pageSize={data.page_size}
            total={data.total}
            onPage={(page) => filters.set({ page: String(page) })}
          />
        </>
      )}
    </>
  );
}
