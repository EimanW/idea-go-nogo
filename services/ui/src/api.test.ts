import { afterEach, describe, expect, it, vi } from "vitest";
import { api, request } from "./api";

describe("request error details", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("formats FastAPI validation details instead of hiding them behind the status code", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({
          detail: [
            {
              loc: ["body", "new_score"],
              msg: "Input should be less than or equal to 5",
            },
          ],
        }),
      }),
    );

    await expect(request("/whatif")).rejects.toMatchObject({
      message: "new_score: Input should be less than or equal to 5",
      status: 422,
    });
  });

  it("sends the gateway's dimension and new_score field names", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ idea_id: "idea-1", version: 2, verdict: {} }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await api.whatif("token", "idea-1", "demand_pain", 3);

    const requestInit = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(JSON.parse(String(requestInit.body))).toEqual({
      dimension: "demand_pain",
      new_score: 3,
    });
  });
});
