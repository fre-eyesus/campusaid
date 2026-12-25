import {
  Building2,
  ClipboardList,
  FileStack,
  FileText,
  LayoutDashboard,
  Library,
  MessageSquareText,
  ScrollText,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react";

import { canManageDocuments, homePathFor, type User } from "@/lib/types";

export type NavItem = { href: string; label: string; icon: LucideIcon };
export type NavGroup = { label?: string; items: NavItem[] };

export function navigationFor(user: User): NavGroup[] {
  const manageDocuments = {
    href: "/documents/manage",
    label: "Manage documents",
    icon: FileStack,
  };
  const groups: NavGroup[] = [
    {
      items: [
        { href: homePathFor(user.role), label: "Dashboard", icon: LayoutDashboard },
        { href: "/assistant", label: "AI assistant", icon: MessageSquareText },
      ],
    },
    {
      label: user.role === "student" ? "My requests" : "Requests",
      items: [
        { href: "/inquiries", label: "Course inquiries", icon: ClipboardList },
        { href: "/transcripts", label: "Transcript requests", icon: FileText },
      ],
    },
    {
      label: "Documents",
      items: [
        { href: "/documents", label: "Official documents", icon: Library },
        ...(canManageDocuments(user) ? [manageDocuments] : []),
      ],
    },
  ];
  if (user.role === "admin") {
    groups.push({
      label: "Administration",
      items: [
        { href: "/admin/users", label: "Users and staff", icon: Users },
        { href: "/admin/departments", label: "Departments", icon: Building2 },
        { href: "/admin/activity", label: "Activity log", icon: ScrollText },
        { href: "/admin/settings", label: "Settings", icon: Settings },
      ],
    });
  }
  return groups;
}

/** The most specific link for the current page, so only one is highlighted. */
export function activeHref(groups: NavGroup[], pathname: string): string | undefined {
  return groups
    .flatMap((group) => group.items.map((item) => item.href))
    .filter((href) => pathname === href || pathname.startsWith(`${href}/`))
    .sort((a, b) => b.length - a.length)[0];
}
