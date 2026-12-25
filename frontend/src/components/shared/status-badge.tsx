import {
  Ban,
  CircleCheck,
  CircleDot,
  Clock,
  FileCheck,
  Hourglass,
  LoaderCircle,
  MessageCircleQuestion,
  PackageCheck,
  type LucideIcon,
} from "lucide-react";

import {
  REQUEST_STATUSES,
  type ApprovalStatus,
  type ProcessingStatus,
  type RequestStatus,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const TONES = {
  neutral: "border-border bg-muted text-foreground",
  info: "border-info/30 bg-info/10 text-foreground [&_svg]:text-info",
  warning: "border-warning/40 bg-warning/10 text-foreground [&_svg]:text-warning",
  success: "border-success/30 bg-success/10 text-foreground [&_svg]:text-success",
  danger: "border-destructive/30 bg-destructive/10 text-foreground [&_svg]:text-destructive",
} as const;
type Tone = keyof typeof TONES;

/** Status is always shown as an icon and words; colour only reinforces it. */
export function Tag({
  icon: Icon,
  tone = "neutral",
  children,
}: {
  icon: LucideIcon;
  tone?: Tone;
  children: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium whitespace-nowrap [&_svg]:size-3.5",
        TONES[tone],
      )}
    >
      <Icon aria-hidden />
      {children}
    </span>
  );
}

const REQUEST: Record<RequestStatus, [LucideIcon, Tone]> = {
  submitted: [CircleDot, "neutral"],
  under_review: [Clock, "info"],
  waiting_for_student: [MessageCircleQuestion, "warning"],
  approved: [FileCheck, "info"],
  ready_for_collection: [PackageCheck, "success"],
  resolved: [CircleCheck, "success"],
  completed: [CircleCheck, "success"],
  rejected: [Ban, "danger"],
};

export function StatusBadge({
  status,
  forStudent,
}: {
  status: RequestStatus;
  forStudent?: boolean;
}) {
  const [icon, tone] = REQUEST[status];
  return (
    <Tag icon={icon} tone={tone}>
      {forStudent && status === "waiting_for_student"
        ? "Waiting for you"
        : REQUEST_STATUSES[status]}
    </Tag>
  );
}

const PROCESSING: Record<ProcessingStatus, [LucideIcon, Tone, string]> = {
  queued: [Hourglass, "neutral", "Queued"],
  processing: [LoaderCircle, "info", "Processing"],
  processed: [CircleCheck, "success", "Processed"],
  failed: [Ban, "danger", "Failed"],
};
const APPROVAL: Record<ApprovalStatus, [LucideIcon, Tone, string]> = {
  pending: [Clock, "warning", "Needs approval"],
  approved: [FileCheck, "success", "Approved"],
  rejected: [Ban, "danger", "Not approved"],
};

export function ProcessingBadge({ status }: { status: ProcessingStatus }) {
  const [icon, tone, label] = PROCESSING[status];
  return (
    <Tag icon={icon} tone={tone}>
      {label}
    </Tag>
  );
}

export function ApprovalBadge({ status }: { status: ApprovalStatus }) {
  const [icon, tone, label] = APPROVAL[status];
  return (
    <Tag icon={icon} tone={tone}>
      {label}
    </Tag>
  );
}
