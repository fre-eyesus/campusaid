import { describe, expect, it } from "vitest";

import { homePathFor, safeNextPath } from "./types";
import { registerSchema } from "./validation";

describe("safeNextPath", () => {
  it.each([
    ["/profile", "/profile"],
    ["/admin?tab=users", "/admin?tab=users"],
    ["//evil.example", null],
    ["/\\evil.example", null],
    ["https://evil.example", null],
    ["", null],
    [null, null],
  ])("%s -> %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});

describe("homePathFor", () => {
  it("sends each role to its own area", () => {
    expect(homePathFor("student")).toBe("/dashboard");
    expect(homePathFor("staff")).toBe("/staff");
    expect(homePathFor("admin")).toBe("/admin");
  });
});

describe("registerSchema", () => {
  const valid = {
    full_name: "Hanna Bekele",
    student_id: "ugr/1234/15",
    email: "hanna@example.edu",
    password: "Campus-Aid-2026!",
    password_confirm: "Campus-Aid-2026!",
  };

  it("accepts valid input and normalises the student ID", () => {
    const result = registerSchema.safeParse(valid);
    expect(result.success).toBe(true);
    expect(result.data?.student_id).toBe("UGR/1234/15");
  });

  it("rejects weak or mismatched passwords", () => {
    expect(
      registerSchema.safeParse({ ...valid, password: "short", password_confirm: "short" }).success,
    ).toBe(false);
    const mismatch = registerSchema.safeParse({ ...valid, password_confirm: "Different-2026!" });
    expect(mismatch.error?.issues[0].path).toEqual(["password_confirm"]);
  });
});
