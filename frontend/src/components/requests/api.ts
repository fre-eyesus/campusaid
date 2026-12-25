import type {
  Inquiry,
  InquiryDetail,
  RequestKind,
  Transcript,
  TranscriptDetail,
} from "@/lib/types";
import { INQUIRY_CATEGORIES } from "@/lib/types";

export const API_PATH: Record<RequestKind, string> = {
  inquiry: "/inquiries",
  transcript: "/transcript-requests",
};
export const PAGE_PATH: Record<RequestKind, string> = {
  inquiry: "/inquiries",
  transcript: "/transcripts",
};

export type AnyRequest = Inquiry | Transcript;
export type AnyRequestDetail = InquiryDetail | TranscriptDetail;

export const isInquiry = (request: AnyRequest): request is Inquiry => "category" in request;

export const requestTitle = (request: AnyRequest) =>
  isInquiry(request) ? request.title : request.request_type.name;

export const requestSubtitle = (request: AnyRequest) =>
  isInquiry(request) ? INQUIRY_CATEGORIES[request.category] : request.program;

export const requestKey = (kind: RequestKind, id: string) => ["request", kind, id] as const;
