import { describe, expect, it } from "vitest";

import { getAuthErrorMessage } from "./auth-errors";

describe("authentication error messages", () => {
  it("uses a safe login message instead of exposing backend details", () => {
    const error = Object.assign(new Error("Request failed"), {
      isAxiosError: true,
      response: {
        status: 401,
        data: {
          error: {
            code: "authentication_failed",
            message: "Sensitive internal authentication detail",
          },
        },
      },
    });

    const message = getAuthErrorMessage(error, "login");

    expect(message).toBe("The email or password is incorrect.");
    expect(message).not.toContain("Sensitive internal");
  });
});
