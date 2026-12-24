import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { ApiError, request } from "./client";

const server = setupServer();
beforeAll(() => server.listen());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

test("204 returns undefined", async () => {
  server.use(http.delete("*/api/v1/x", () => new HttpResponse(null, { status: 204 })));
  expect(await request("/x", { method: "DELETE" })).toBeUndefined();
});

test("non-JSON 500 gives network_error", async () => {
  server.use(http.get("*/api/v1/x", () => new HttpResponse("boom", { status: 500 })));
  await expect(request("/x")).rejects.toMatchObject({ status: 500, code: "network_error" });
});

test("parses error body", async () => {
  server.use(
    http.get("*/api/v1/x", () =>
      HttpResponse.json({ error: { code: "scanned_pdf", message: "m", field: "resume_file" } }, { status: 422 }),
    ),
  );
  const e = await request("/x").catch((x: unknown) => x);
  expect(e).toBeInstanceOf(ApiError);
  expect(e).toMatchObject({ code: "scanned_pdf", field: "resume_file" });
});
