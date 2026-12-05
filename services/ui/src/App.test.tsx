import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { StudentProfile, StreamEvent, Verdict } from "./types";

const mocks = vi.hoisted(() => ({
  api: {
    register: vi.fn(),
    login: vi.fn(),
    whoami: vi.fn(),
    getProfile: vi.fn(),
    putProfile: vi.fn(),
    discover: vi.fn(),
    validate: vi.fn(),
    getRun: vi.fn(),
    answer: vi.fn(),
    approve: vi.fn(),
    ideas: vi.fn(),
    versions: vi.fn(),
    compare: vi.fn(),
    whatif: vi.fn(),
    challenge: vi.fn(),
  },
  streamRunEvents: vi.fn(),
}));

vi.mock("./api", () => ({
  api: mocks.api,
  streamRunEvents: mocks.streamRunEvents,
  ApiError: class ApiError extends Error {
    constructor(message: string, readonly status: number) {
      super(message);
    }
  },
}));

import App from "./App";
import { api } from "./api";

const profile: StudentProfile = {
  user_id: "user-1",
  skills: ["python"],
  hours_per_week: 10,
  weeks_available: 12,
  team_size: 2,
  compute: "laptop",
  goal: "portfolio",
  interests: ["education"],
};

function makeVerdict(version: number, verdict: "PIVOT" | "GO", score: number): Verdict {
  return {
    idea_id: "validated-idea",
    version,
    run_id: "run-1",
    verdict,
    stability: version === 1 ? "BORDERLINE" : "STABLE",
    score,
    confidence: 0.9,
    gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" },
    gate_reasons: {},
    weights: {
      demand_pain: 15,
      competition: 15,
      differentiation: 15,
      feasibility: 25,
      risk: 10,
      learning: 20,
    },
    thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
    scores: [
      {
        dimension: "competition",
        score: version === 1 ? 2 : 3,
        confidence: 0.9,
        evidence_ids: ["claim-competition"],
        features: {},
        reason: "Evidence supports this estimate.",
        rubric_version: "r1",
        model: "scorer-v1",
      },
    ],
    evidence: [],
    weakest_dimension: "competition",
    what_would_make_go:
      version === 1
        ? [{
            change: "Raise competition from 2 to 3",
            dimension: "competition",
            from_score: 2,
            to_score: 3,
            new_score: 73.5,
            new_verdict: "GO",
          }]
        : [],
    sensitivity: { runs: 14, flipped: version === 1, flips: [] },
    versions: { engine: "m11@v1", rubrics: "r1", profile_weights: "w1" },
  };
}

const versionOne = makeVerdict(1, "PIVOT", 69);
const versionTwo = makeVerdict(2, "GO", 73.5);
const versionThree = {
  ...makeVerdict(3, "PIVOT", 72),
  stability: "BORDERLINE" as const,
  scores: [{
    ...makeVerdict(3, "PIVOT", 72).scores[0],
    score: 2.5,
    confidence: 0.8,
  }],
};

async function openValidatedVerdict() {
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole("button", { name: /^Validate$/ }));
  await user.type(screen.getByLabelText("Idea title"), "Study planner");
  await user.type(screen.getByLabelText("Describe your idea"), "A study planner for students");
  await user.click(screen.getByRole("button", { name: "Validate idea" }));
  await screen.findByText("PIVOT");
  await user.click(screen.getByRole("button", { name: "What would make this GO?" }));
  return user;
}

describe("Validate verdict actions", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    sessionStorage.setItem("idea-token", "test-token");
    mocks.api.whoami.mockResolvedValue({ user_id: profile.user_id });
    mocks.api.getProfile.mockResolvedValue({ profile, profile_version: 1 });
    mocks.api.ideas.mockResolvedValue([]);
    mocks.api.validate.mockResolvedValue({ run_id: "run-1", cache_hit: false });
    mocks.api.getRun.mockResolvedValue({
      run_id: "run-1",
      kind: "validate",
      status: "completed",
      cost_usd: 0,
      result: versionOne,
    });
    mocks.api.whatif.mockResolvedValue({
      idea_id: versionTwo.idea_id,
      version: 2,
      verdict: versionTwo,
    });
    mocks.api.challenge.mockResolvedValue({
      accepted: true,
      reason: "The challenge was supported by the evidence.",
      version: 3,
      verdict: versionThree,
    });
    mocks.streamRunEvents.mockImplementation(
      async (
        _token: string,
        _runId: string,
        _signal: AbortSignal,
        onEvent: (event: StreamEvent) => void,
      ) => {
        onEvent({
          type: "done",
          agent: "verdict",
          detail: { status: "completed", result: versionOne },
          cost_usd_total: 0.03,
          ts: "2026-01-01T00:00:00Z",
        });
      },
    );
  });

  it("applies the target dimension score and renders the returned version 2", async () => {
    const user = await openValidatedVerdict();
    await user.click(screen.getByRole("button", { name: "Apply (version 2)" }));

    await screen.findByText("Version 2");
    expect(api.whatif).toHaveBeenCalledWith(
      "test-token",
      "validated-idea",
      "competition",
      3,
    );
    expect(screen.getByText("GO")).toBeInTheDocument();
    expect(screen.getByText("73.5")).toBeInTheDocument();
    expect(screen.getByText("STABLE")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Version 2 created.");

    await user.click(screen.getByRole("button", { name: "Challenge" }));
    await screen.findByText("Objection accepted; claim weakened: The challenge was supported by the evidence.");
    expect(await screen.findByText("Version 3")).toBeInTheDocument();
    expect(screen.getByText("72.0")).toBeInTheDocument();
    expect(screen.getByText("2.5 / 5")).toBeInTheDocument();
    expect(screen.getByText("Version 3 created.")).toBeInTheDocument();
    expect(screen.getByText("PIVOT")).toBeInTheDocument();
    expect(api.challenge).toHaveBeenCalledWith(
      "test-token",
      "validated-idea",
      "claim-competition",
    );
  });

  it("submits one validation and keeps its single event stream through done", async () => {
    const user = userEvent.setup();
    let finishStream: (() => void) | undefined;
    mocks.streamRunEvents.mockImplementation(
      async (
        _token: string,
        _runId: string,
        _signal: AbortSignal,
        onEvent: (event: StreamEvent) => void,
      ) => {
        onEvent({
          type: "agent_started",
          agent: "orchestrator",
          detail: { step: "analysis" },
          cost_usd_total: 0,
          ts: "2026-01-01T00:00:00Z",
        });
        await new Promise<void>((resolve) => {
          finishStream = () => {
            onEvent({
              type: "tool_call",
              agent: "scout",
              detail: { tool: "search" },
              cost_usd_total: 0.01,
              ts: "2026-01-01T00:00:01Z",
            });
            onEvent({
              type: "done",
              agent: "verdict",
              detail: { status: "completed", result: versionOne },
              cost_usd_total: 0.03,
              ts: "2026-01-01T00:00:02Z",
            });
            resolve();
          };
        });
      },
    );
    render(<App />);
    await user.click(screen.getByRole("button", { name: /^Validate$/ }));
    await user.type(screen.getByLabelText("Idea title"), "Study planner");
    await user.type(screen.getByLabelText("Describe your idea"), "A study planner for students");
    await user.click(screen.getByRole("button", { name: "Validate idea" }));

    await waitFor(() => expect(mocks.streamRunEvents).toHaveBeenCalledTimes(1));
    const submit = screen.getByRole("button", { name: "Validate idea" });
    expect(submit).toBeDisabled();
    await user.click(submit);
    expect(api.validate).toHaveBeenCalledTimes(1);
    expect(mocks.streamRunEvents).toHaveBeenCalledTimes(1);

    finishStream?.();
    expect(await screen.findByText("Done · verdict")).toBeInTheDocument();
    expect(await screen.findByText("Version 1")).toBeInTheDocument();
    expect(api.getRun).toHaveBeenCalledTimes(1);
  });

  it("logs what-if failures and shows the server detail in the alert banner", async () => {
    const user = await openValidatedVerdict();
    const error = new Error("new_score: Input should be less than or equal to 5");
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    vi.mocked(api.whatif).mockRejectedValue(error);

    await user.click(screen.getByRole("button", { name: "Apply (version 2)" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(error.message);
    expect(consoleError).toHaveBeenCalledWith("What-if request failed", error);
  });
});
