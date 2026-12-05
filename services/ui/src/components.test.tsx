import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApprovalModal, LiveRunPanel, ProfileForm, VerdictCard } from "./components";
import type { Dimension, StreamEvent, Verdict, VerdictType } from "./types";

const dimensions: Dimension[] = [
  "demand_pain",
  "competition",
  "differentiation",
  "feasibility",
  "risk",
  "learning",
];

function makeVerdict(verdict: VerdictType): Verdict {
  return {
    idea_id: "idea-1",
    version: 1,
    run_id: "run-1",
    verdict,
    stability: "BORDERLINE",
    score: verdict === "INSUFFICIENT_EVIDENCE" ? null : 70.5,
    confidence: verdict === "INSUFFICIENT_EVIDENCE" ? null : 0.9,
    gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" },
    gate_reasons: verdict === "INSUFFICIENT_EVIDENCE"
      ? { evidence: "Missing 2 sources and 1 platform." }
      : {},
    weights: {
      demand_pain: 15,
      competition: 15,
      differentiation: 15,
      feasibility: 25,
      risk: 10,
      learning: 20,
    },
    thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
    scores: dimensions.map((dimension) => ({
      dimension,
      score: verdict === "INSUFFICIENT_EVIDENCE" ? null : 3.5,
      confidence: 0.9,
      evidence_ids: [`evidence-${dimension}`],
      features: {},
      reason: "Evidence supports this estimate.",
      rubric_version: "r1",
      model: "scorer-v1",
    })),
    evidence: [],
    weakest_dimension: null,
    what_would_make_go: [],
    sensitivity: { runs: 14, flipped: true, flips: [{ change: "weight adjustment", score: 69.8, verdict: "PIVOT" }] },
    versions: { engine: "m11@v1", rubrics: "r1", profile_weights: "w1" },
  };
}

describe("VerdictCard", () => {
  it.each(["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"] as const)(
    "renders the %s verdict",
    (verdict) => {
      render(<VerdictCard verdict={makeVerdict(verdict)} />);
      expect(screen.getByText(verdict)).toBeInTheDocument();
    },
  );

  it("shows missing items without guessed dimension scores", () => {
    render(<VerdictCard verdict={makeVerdict("INSUFFICIENT_EVIDENCE")} />);
    expect(screen.getAllByText(/Missing 2 sources and 1 platform/)).toHaveLength(1);
    expect(screen.getByText(/scores are not shown/i)).toBeInTheDocument();
    expect(screen.queryByLabelText("Dimension scores")).not.toBeInTheDocument();
    expect(screen.queryByText(/3\.5 \/ 5/)).not.toBeInTheDocument();
  });

  it("applies a suggested stable-go score through its callback", async () => {
    const user = userEvent.setup();
    const onWhatIf = vi.fn();
    const verdict = makeVerdict("PIVOT");
    verdict.what_would_make_go = [{
      change: "Raise competition score",
      dimension: "competition",
      from_score: 2,
      to_score: 3,
      new_score: 3,
      new_verdict: "GO",
    }];
    render(<VerdictCard verdict={verdict} onWhatIf={onWhatIf} />);
    await user.click(screen.getByRole("button", { name: "What would make this GO?" }));
    await user.click(screen.getByRole("button", { name: "Apply (version 2)" }));
    expect(onWhatIf).toHaveBeenCalledWith("competition", 3);
  });

  it("reports a challenged claim as removed when the critic rejects it", async () => {
    const user = userEvent.setup();
    render(<VerdictCard verdict={makeVerdict("GO")} onChallenge={() => ({
      accepted: false,
      reason: "The cited evidence supports this claim.",
    })} />);
    await user.click(screen.getAllByRole("button", { name: "Challenge" })[0]);
    expect(await screen.findByText(/Claim defended.*cited evidence supports/)).toBeInTheDocument();
  });

  it("shows score and confidence reductions when an objection is accepted", async () => {
    const user = userEvent.setup();
    render(<VerdictCard verdict={makeVerdict("GO")} onChallenge={() => ({
      accepted: true,
      score_before: 3.5,
      score_after: 3,
      confidence_before: 0.9,
      confidence_after: 0.8,
      reason: "Evidence does not fully support the claim.",
    })} />);
    await user.click(screen.getAllByRole("button", { name: "Challenge" })[0]);
    expect(await screen.findByText(/Score 3\.5 → 3\.0.*Confidence 90% → 80%/)).toBeInTheDocument();
  });

  it("links matching evidence items and marks unmatched ids as missing", () => {
    const verdict = makeVerdict("GO");
    verdict.evidence = [{
      evidence_id: "evidence-demand_pain",
      card_id: "card-1",
      quote: "Students need better study groups.",
      source: "Hacker News",
      url: "https://news.ycombinator.com/item?id=123",
      retrieved_at: "2026-01-01T00:00:00Z",
    }];
    render(<VerdictCard verdict={verdict} />);
    const evidenceLink = screen.getByRole("link", {
      name: /Hacker News.*Students need better study groups/,
    });
    expect(evidenceLink).toHaveAttribute("href", "https://news.ycombinator.com/item?id=123");
    expect(evidenceLink).toHaveAttribute("target", "_blank");
    expect(screen.getAllByText(/source missing/)).toHaveLength(5);
  });
});

describe("ApprovalModal", () => {
  it("calls approve and decline with the selected decision", async () => {
    const user = userEvent.setup();
    const event: StreamEvent = {
      type: "approval_needed",
      agent: "orchestrator",
      detail: { estimated_cost: 2, budget: 1 },
      cost_usd_total: 0.5,
      ts: "2026-01-01T00:00:00Z",
    };
    const onDecision = vi.fn();
    const { rerender } = render(<ApprovalModal event={event} onDecision={onDecision} />);
    expect(screen.getByText("Budget:")).toHaveTextContent("$1.00");
    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(onDecision).toHaveBeenLastCalledWith(true);
    rerender(<ApprovalModal event={event} onDecision={onDecision} />);
    await user.click(screen.getByRole("button", { name: "Decline" }));
    expect(onDecision).toHaveBeenLastCalledWith(false);
  });
});

describe("ProfileForm", () => {
  it("blocks negative hours and reports a validation message", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    render(<ProfileForm profile={null} userId="user-1" version={0} onSave={onSave} />);
    fireEvent.change(screen.getByLabelText("Hours per week"), { target: { value: "-1" } });
    await user.click(screen.getByRole("button", { name: "Save profile" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/non-negative hours/i);
    expect(onSave).not.toHaveBeenCalled();
  });
});

describe("LiveRunPanel", () => {
  it("renders streamed agent, tool, and spend events", () => {
    const events: StreamEvent[] = [
      { type: "agent_started", agent: "scout", detail: { step: "research" }, cost_usd_total: 0, ts: "2026-01-01T00:00:00Z" },
      { type: "tool_call", agent: "scout", detail: { tool: "search" }, cost_usd_total: 0, ts: "2026-01-01T00:00:01Z" },
      { type: "spend", agent: "orchestrator", detail: { delta_usd: 0.03 }, cost_usd_total: 0.03, ts: "2026-01-01T00:00:02Z" },
    ];
    render(<LiveRunPanel runId="run-1" status="Running" events={events} />);
    expect(screen.getByText("Current agent:")).toBeInTheDocument();
    expect(screen.getByText("Tool Call · scout")).toBeInTheDocument();
    expect(screen.getAllByText("$0.03")).toHaveLength(2);
    expect(screen.getByText(/Running cost:/)).toBeInTheDocument();
  });

  it("renders a streamed clarifying question", () => {
    const question: StreamEvent = {
      type: "question",
      agent: "clarifier",
      detail: { question_id: "q1", question: "Who is this for?" },
      cost_usd_total: 0,
      ts: "2026-01-01T00:00:00Z",
    };
    render(
      <LiveRunPanel
        runId="run-1"
        status="Running"
        events={[question]}
        question={question}
        onAnswer={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Who is this for?")).toBeInTheDocument();
  });
});
