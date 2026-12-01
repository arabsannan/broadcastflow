import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, renderHook, type RenderOptions } from "@testing-library/react";
import type { ReactElement, ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";

/** A fresh client per test: no retries, so failures surface immediately. */
export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function providers(client: QueryClient, route: string) {
  return function Providers({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[route]}>{children}</MemoryRouter>
      </QueryClientProvider>
    );
  };
}

export function renderWithClient(
  ui: ReactElement,
  {
    client = makeQueryClient(),
    route = "/",
    ...options
  }: RenderOptions & { client?: QueryClient; route?: string } = {}
) {
  return { client, ...render(ui, { wrapper: providers(client, route), ...options }) };
}

export function renderHookWithClient<T>(hook: () => T, client = makeQueryClient()) {
  return { client, ...renderHook(hook, { wrapper: providers(client, "/") }) };
}
