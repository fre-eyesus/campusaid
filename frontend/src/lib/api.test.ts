import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, fieldErrors } from "./api";

function mockFetch(response: Response | Error) {
  const fn = vi.fn(() =>
    response instanceof Error ? Promise.reject(response) : Promise.resolve(response),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("calls the same-origin /api/v1 path with credentials and returns JSON", async () => {
    const fetchFn = mockFetch(json(200, { status: "ok" }));

    await expect(api.get("/health")).resolves.toEqual({ status: "ok" });

    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/health");
    expect(init.credentials).toBe("include");
    expect(init.method).toBe("GET");
  });

  it("serialises JSON bodies and sets Content-Type", async () => {
    const fetchFn = mockFetch(json(201, { id: "1" }));

    await api.post("/things", { name: "x" });

    const init = (fetchFn.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect(init.body).toBe('{"name":"x"}');
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });

  it("maps the backend error envelope to ApiError", async () => {
    mockFetch(json(404, { error: { code: "NOT_FOUND", message: "Inquiry not found." } }));

    const error = await api.get("/inquiries/1").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: "NOT_FOUND", message: "Inquiry not found." });
  });

  it("handles non-envelope error responses", async () => {
    mockFetch(new Response("<html>Bad gateway</html>", { status: 502 }));

    await expect(api.get("/health")).rejects.toMatchObject({ status: 502, code: "HTTP_ERROR" });
  });

  it("reports network failures without leaking details", async () => {
    mockFetch(new TypeError("Failed to fetch"));

    await expect(api.get("/health")).rejects.toMatchObject({ status: 0, code: "NETWORK_ERROR" });
  });
});

describe("session handling", () => {
  afterEach(() => {
    document.cookie = "ca_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
  });

  it("sends the CSRF cookie as a header on unsafe requests only", async () => {
    document.cookie = "ca_csrf=token-123";
    const fetchFn = vi.fn(() => Promise.resolve(json(200, {})));
    vi.stubGlobal("fetch", fetchFn);

    await api.patch("/users/me", { full_name: "A" });
    await api.get("/users/me");

    const headersOf = (i: number) =>
      new Headers((fetchFn.mock.calls[i] as unknown as [string, RequestInit])[1].headers);
    expect(headersOf(0).get("X-CSRF-Token")).toBe("token-123");
    expect(headersOf(1).get("X-CSRF-Token")).toBeNull();
  });

  it("refreshes the session once on 401 and retries the request", async () => {
    document.cookie = "ca_csrf=before";
    const responses = [
      json(401, { error: { code: "SESSION_EXPIRED", message: "Expired" } }),
      json(200, { user: {} }), // refresh
      json(200, { id: "me" }), // retry
    ];
    const fetchFn = vi.fn(() => Promise.resolve(responses.shift()!));
    vi.stubGlobal("fetch", fetchFn);

    await expect(api.get("/auth/me")).resolves.toEqual({ id: "me" });
    const urls = fetchFn.mock.calls.map((call) => (call as unknown as [string])[0]);
    expect(urls).toEqual(["/api/v1/auth/me", "/api/v1/auth/refresh", "/api/v1/auth/me"]);
  });

  it("uses a session that another tab has just renewed", async () => {
    document.cookie = "ca_csrf=before";
    const fetchFn = vi.fn(() => {
      const first = fetchFn.mock.calls.length === 1;
      if (first) document.cookie = "ca_csrf=renewed-by-another-tab";
      return Promise.resolve(
        first ? json(401, { error: { code: "SESSION_EXPIRED", message: "x" } }) : json(200, "ok"),
      );
    });
    vi.stubGlobal("fetch", fetchFn);
    await expect(api.get("/auth/me")).resolves.toBe("ok");
    expect(fetchFn).toHaveBeenCalledTimes(2); // no renewal of its own
  });

  it("doesn't try to renew without a session", async () => {
    const fetchFn = mockFetch(json(401, { error: { code: "NOT_AUTHENTICATED", message: "x" } }));
    await expect(api.get("/auth/me")).rejects.toMatchObject({ status: 401 });
    expect(fetchFn).toHaveBeenCalledTimes(1);
  });

  it("gives up when the refresh fails", async () => {
    document.cookie = "ca_csrf=before";
    const responses = [
      json(401, { error: { code: "SESSION_EXPIRED", message: "Expired" } }),
      json(401, { error: { code: "SESSION_EXPIRED", message: "Expired" } }),
    ];
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(responses.shift()!)),
    );

    await expect(api.get("/users/me")).rejects.toMatchObject({ status: 401 });
  });

  it("never refreshes for the login endpoint", async () => {
    const fetchFn = mockFetch(
      json(401, { error: { code: "INVALID_CREDENTIALS", message: "Invalid email or password." } }),
    );
    await expect(api.post("/auth/login", {})).rejects.toMatchObject({
      code: "INVALID_CREDENTIALS",
    });
    expect(fetchFn).toHaveBeenCalledTimes(1);
  });
});

describe("fieldErrors", () => {
  it("reads validation lists and conflict maps", () => {
    const validation = new ApiError(422, "VALIDATION_ERROR", "Invalid", {
      fields: [{ field: "email", message: "Value error, Enter a valid email." }],
    });
    const conflict = new ApiError(409, "CONFLICT", "Taken", {
      fields: { student_id: "This student ID is already registered." },
    });
    expect(fieldErrors(validation)).toEqual({ email: "Enter a valid email." });
    expect(fieldErrors(conflict)).toEqual({ student_id: "This student ID is already registered." });
    expect(fieldErrors(new Error("x"))).toEqual({});
  });
});
