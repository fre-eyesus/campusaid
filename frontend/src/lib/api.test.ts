import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "./api";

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
