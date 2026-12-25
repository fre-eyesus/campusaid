import { NextResponse, type NextRequest } from "next/server";

/**
 * Route guard for user experience only: it keeps signed-out visitors away from app
 * pages and signed-in users away from the sign-in pages. The backend enforces every
 * permission on every request, so nothing here is a security boundary.
 */

const APP_PREFIXES = [
  "/dashboard",
  "/staff",
  "/admin",
  "/profile",
  "/assistant",
  "/inquiries",
  "/transcripts",
  "/documents",
  "/notifications",
];
const GUEST_ONLY = ["/login", "/register"];

type Role = "student" | "staff" | "admin";

function roleFromAccessToken(token: string | undefined): Role | null {
  if (!token) return null;
  try {
    // Decoded without verification: only used to pick a landing page.
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    if (typeof payload.exp === "number" && payload.exp * 1000 < Date.now()) return null;
    return ["student", "staff", "admin"].includes(payload.role) ? (payload.role as Role) : null;
  } catch {
    return null;
  }
}

function homeFor(role: Role): string {
  return role === "admin" ? "/admin" : role === "staff" ? "/staff" : "/dashboard";
}

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  // The CSRF cookie lives as long as the refresh token, so it means "a session may exist".
  const maySignIn = request.cookies.has("ca_csrf") || request.cookies.has("ca_access");

  if (APP_PREFIXES.some((p) => pathname === p || pathname.startsWith(`${p}/`)) && !maySignIn) {
    const url = new URL("/login", request.url);
    url.searchParams.set("next", `${pathname}${search}`);
    return NextResponse.redirect(url);
  }

  if (GUEST_ONLY.includes(pathname)) {
    const role = roleFromAccessToken(request.cookies.get("ca_access")?.value);
    if (role) return NextResponse.redirect(new URL(homeFor(role), request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/staff/:path*",
    "/admin/:path*",
    "/profile/:path*",
    "/assistant/:path*",
    "/inquiries/:path*",
    "/transcripts/:path*",
    "/documents/:path*",
    "/notifications/:path*",
    "/login",
    "/register",
  ],
};
