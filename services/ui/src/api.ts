import type { ChallengeResult, Dimension, Idea, StudentProfile, StreamEvent, Verdict } from "./types";

declare global {
  interface Window {
    __CONFIG__?: { API_BASE_URL?: string };
  }
}

export const apiBaseUrl = (window.__CONFIG__?.API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

function getErrorMessage(detail: unknown): string | undefined {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item) => {
      if (typeof item !== "object" || item === null || !("msg" in item)) return [];
      const message = item.msg;
      if (typeof message !== "string") return [];
      const location =
        "loc" in item && Array.isArray(item.loc)
          ? item.loc.filter((part: unknown) => part !== "body").map(String).join(".")
          : "";
      return [location ? `${location}: ${message}` : message];
    });
    if (messages.length > 0) return messages.join("; ");
  }
  if (typeof detail === "object" && detail !== null) {
    return JSON.stringify(detail);
  }
  return undefined;
}

export async function request<T>(
  path: string,
  token?: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      message = getErrorMessage(body.detail) ?? message;
    } catch {
      // Keep the HTTP status message when an error response is not JSON.
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export const api = {
  register: (email: string, password: string) =>
    request<{ access_token: string }>("/auth/register", undefined, {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/auth/login", undefined, {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  whoami: (token: string) => request<{ user_id: string }>("/auth/whoami", token),
  getProfile: (token: string) =>
    request<{ profile: StudentProfile; profile_version: number }>("/profile", token),
  putProfile: (token: string, profile: StudentProfile) =>
    request<{ profile: StudentProfile; profile_version: number }>("/profile", token, {
      method: "PUT",
      body: JSON.stringify(profile),
    }),
  discover: (token: string, query: string) =>
    request<{ run_id: string; cache_hit: boolean }>("/discover", token, {
      method: "POST",
      body: JSON.stringify({ query }),
    }),
  validate: (token: string, idea_text: string, title: string, idea_id?: string) =>
    request<{ run_id: string; cache_hit: boolean }>("/validate", token, {
      method: "POST",
      body: JSON.stringify({ idea_text, title, ...(idea_id ? { idea_id } : {}) }),
    }),
  getRun: (token: string, runId: string) =>
    request<{ run_id: string; kind: string; status: string; cost_usd: number; result: unknown }>(
      `/runs/${encodeURIComponent(runId)}`,
      token,
    ),
  answer: (token: string, runId: string, question_id: string, answer: string) =>
    request<{ accepted: boolean }>(`/runs/${encodeURIComponent(runId)}/answer`, token, {
      method: "POST",
      body: JSON.stringify({ question_id, answer }),
    }),
  approve: (token: string, runId: string, approve: boolean) =>
    request(`/runs/${encodeURIComponent(runId)}/approve`, token, {
      method: "POST",
      body: JSON.stringify({ approve }),
    }),
  ideas: (token: string) => request<Idea[]>("/ideas", token),
  versions: (token: string, ideaId: string) =>
    request<Array<{ version: number; text: string; created_at: string }>>(
      `/ideas/${encodeURIComponent(ideaId)}/versions`,
      token,
    ),
  compare: (token: string, a: string, b: string) =>
    request<{
      idea_a: { id: string; verdict: string | null };
      idea_b: { id: string; verdict: string | null };
      dimensions: Record<string, { a: number | null; b: number | null }>;
    }>(`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`, token),
  whatif: (token: string, ideaId: string, dimension: Dimension, new_score: number) =>
    request<{ idea_id: string; version: number; verdict: Verdict }>(
      `/ideas/${encodeURIComponent(ideaId)}/whatif`,
      token,
      { method: "POST", body: JSON.stringify({ dimension, new_score }) },
    ),
  challenge: (token: string, ideaId: string, claim_id: string) =>
    request<ChallengeResult>(
      `/ideas/${encodeURIComponent(ideaId)}/challenge`,
      token,
      { method: "POST", body: JSON.stringify({ claim_id }) },
    ),
};

export async function streamRunEvents(
  token: string,
  runId: string,
  signal: AbortSignal,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const response = await fetch(
    `${apiBaseUrl}/runs/${encodeURIComponent(runId)}/events`,
    { headers: { Authorization: `Bearer ${token}` }, signal },
  );
  if (!response.ok) throw new ApiError(`Event stream failed (${response.status})`, response.status);
  if (!response.body) throw new Error("The browser does not support streamed responses.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const data = block
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trim())
        .join("\n");
      if (data) onEvent(JSON.parse(data) as StreamEvent);
    }
    if (done) break;
  }
}
