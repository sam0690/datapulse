import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import * as React from "react";
import { expect, test, vi } from "vitest";

const GET = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", () => ({ api: { GET } }));

import { PipelinePicker, type PickedPipeline } from "./pipeline-picker";

test("typing sends one debounced search, and only a matching row can be picked", async () => {
  GET.mockImplementation(async (_path, { params }) => {
    const q: string | undefined = params.query.q;
    const items = [{ id: "1", name: "billing", criticality: "P2" }, { id: "2", name: "orders", criticality: "P1" }];
    return { data: { items: items.filter((p) => !q || p.name.includes(q)), next_cursor: null } };
  });
  const picked = vi.fn();
  const Host = () => {
    const [value, setValue] = React.useState<PickedPipeline | null>(null);
    return <PipelinePicker value={value} onChange={(p) => { setValue(p); picked(p); }} />;
  };
  render(<QueryClientProvider client={new QueryClient()}><Host /></QueryClientProvider>);

  const input = screen.getByLabelText("Pipeline");
  fireEvent.focus(input);
  await screen.findByRole("option", { name: /billing/ }); // opens as a dropdown

  for (const v of ["o", "or", "ord"]) fireEvent.change(input, { target: { value: v } });
  fireEvent.keyDown(input, { key: "Enter" }); // too early: must not take "billing"
  expect(picked).not.toHaveBeenCalledWith(expect.objectContaining({ id: "1" }));

  await screen.findByRole("option", { name: /orders/ });
  expect(GET.mock.calls.map((c) => c[1].params.query.q)).toEqual([undefined, "ord"]);

  fireEvent.keyDown(input, { key: "Enter" });
  expect(picked).toHaveBeenLastCalledWith({ id: "2", name: "orders" });
  expect(input).toHaveValue("orders");

  fireEvent.change(input, { target: { value: "order" } }); // editing drops the pick
  expect(picked).toHaveBeenLastCalledWith(null);
});
