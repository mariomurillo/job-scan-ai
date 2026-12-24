import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import RewritePage from "../../../pages/RewritePage";
import RewriteStartPage from "../../../pages/RewriteStartPage";

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>;
}

export function renderRewrite(url: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path="/rewrites/:rid" element={<RewritePage />} />
          <Route path="/scans/:id/rewrite" element={<RewriteStartPage />} />
          <Route path="/scans/:id" element={<Where />} />
          <Route path="/" element={<Where />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

export const apiErr = (status: number, code: string, details?: Record<string, unknown>, field?: string) =>
  new Response(JSON.stringify({ error: { code, message: "m", ...(field ? { field } : {}), ...(details ? { details } : {}) } }), {
    status,
    headers: { "Content-Type": "application/json" },
  });
