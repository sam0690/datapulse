import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import * as React from "react";
import { expect, test, vi } from "vitest";

const { GET, POST } = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ api: { GET, POST } }));

import { useCauseActions, useCauses } from "./hooks";

test("a category added by an admin reaches the resolve form without a reload", async () => {
  const names = ["schema change"];
  GET.mockImplementation(async () => ({ data: names.map((name, id) => ({ id, name })) }));
  POST.mockImplementation(async (_path, { body }) => {
    names.push(body.name);
    return { data: [] };
  });
  const client = new QueryClient();
  const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  const { result } = renderHook(() => ({ causes: useCauses(), actions: useCauseActions() }), { wrapper });
  await waitFor(() => expect(result.current.causes.data).toHaveLength(1));

  await act(async () => void (await result.current.actions.create({ name: "expired token", description: null })));

  await waitFor(() => expect(result.current.causes.data?.map((c) => c.name)).toContain("expired token"));
});
