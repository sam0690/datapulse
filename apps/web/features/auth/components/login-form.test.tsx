import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { LoginForm } from "./login-form";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

it("shows each error under its own field and focuses the first bad one", async () => {
  render(<LoginForm />);
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  const email = await screen.findByLabelText("Username or email");
  await waitFor(() => expect(email).toHaveAttribute("aria-invalid", "true"));
  expect(email).toHaveAccessibleDescription("Write your username or email");
  expect(screen.getByLabelText("Password")).toHaveAccessibleDescription("Write your password");
  expect(email).toHaveFocus();
});

it("says so when the password is wrong", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 401 }));
  render(<LoginForm />);
  fireEvent.change(screen.getByLabelText("Username or email"), { target: { value: "a@b.co" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "x" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("Username or password is wrong. Try again.")).toBeInTheDocument();
});
