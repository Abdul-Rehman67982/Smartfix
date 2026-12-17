import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import {
  confirmEmailChangeApiV1AuthConfirmEmailChangePost,
  verifyEmailApiV1AuthVerifyEmailPost,
} from "../../../api/generated/authentication/authentication";
import VerifyEmailPage from "./VerifyEmailPage";

vi.mock("../../../api/generated/authentication/authentication", () => ({
  confirmEmailChangeApiV1AuthConfirmEmailChangePost: vi.fn(),
  verifyEmailApiV1AuthVerifyEmailPost: vi.fn(),
}));

function renderVerifyPage(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/login" element={<p>Email verified. Sign in.</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("VerifyEmailPage", () => {
  beforeEach(() => {
    vi.mocked(verifyEmailApiV1AuthVerifyEmailPost).mockResolvedValue({
      message: "Email verified.",
    });
    vi.mocked(
      confirmEmailChangeApiV1AuthConfirmEmailChangePost,
    ).mockResolvedValue({ message: "Email changed." });
  });

  it("verifies the token and redirects to sign in", async () => {
    renderVerifyPage("/verify-email?token=valid-verification-token");

    expect(
      await screen.findByText("Email verified. Sign in."),
    ).toBeInTheDocument();
    expect(verifyEmailApiV1AuthVerifyEmailPost).toHaveBeenCalledWith({
      token: "valid-verification-token",
    });
  });

  it("uses the email-change confirmation operation for that link purpose", async () => {
    renderVerifyPage(
      "/verify-email?token=email-change-token&purpose=email_change",
    );

    await screen.findByText("Email verified. Sign in.");
    expect(
      confirmEmailChangeApiV1AuthConfirmEmailChangePost,
    ).toHaveBeenCalledWith({ token: "email-change-token" });
    expect(verifyEmailApiV1AuthVerifyEmailPost).not.toHaveBeenCalled();
  });

  it("shows a recoverable error for an invalid link", async () => {
    vi.mocked(verifyEmailApiV1AuthVerifyEmailPost).mockRejectedValue(
      new Error("invalid token"),
    );
    renderVerifyPage("/verify-email?token=expired-token");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This verification link is invalid or expired",
    );
    expect(screen.getByRole("link", { name: "Go to sign in" })).toHaveAttribute(
      "href",
      "/login",
    );
  });

  it("shows an error and does not call the API when the token is missing", async () => {
    renderVerifyPage("/verify-email");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This verification link is missing its token.",
    );
    await waitFor(() => {
      expect(verifyEmailApiV1AuthVerifyEmailPost).not.toHaveBeenCalled();
    });
  });
});
