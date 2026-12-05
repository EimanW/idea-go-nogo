import { useEffect, useState, type FormEvent } from "react";
import type { ChallengeResult, Dimension, Idea, StudentProfile, StreamEvent, Verdict } from "./types";

const DIMENSIONS: Dimension[] = [
  "demand_pain",
  "competition",
  "differentiation",
  "feasibility",
  "risk",
  "learning",
];
const GATES = ["evidence", "feasibility", "risk", "duplicate"] as const;

const titleCase = (value: string) =>
  value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());

export function VerdictCard({
  verdict,
  ideaTitle,
  onWhatIf,
  onChallenge,
}: {
  verdict: Verdict;
  ideaTitle?: string;
  onWhatIf?: (dimension: Dimension, score: number) => void;
  onChallenge?: (
    claimId: string,
  ) => ChallengeResult | boolean | void | Promise<ChallengeResult | boolean | void>;
}) {
  const [challenged, setChallenged] = useState<Record<string, string>>({});
  const [showGoOptions, setShowGoOptions] = useState(false);
  const isInsufficient = verdict.verdict === "INSUFFICIENT_EVIDENCE";
  const gatesPass = GATES.every((gate) => verdict.gates[gate] === "pass");
  const evidenceById = new Map(verdict.evidence.map((item) => [item.evidence_id, item]));

  return (
    <article className="card verdict-card" aria-label="Verdict card">
      <header className="verdict-heading">
        <div>
          <p className="eyebrow">{ideaTitle ?? "Idea verdict"}</p>
          <h2>
            <span className={`badge badge-${verdict.verdict.toLowerCase().replaceAll("_", "-")}`}>
              {verdict.verdict}
            </span>
          </h2>
        </div>
        <div className="verdict-summary">
          {!isInsufficient && <span className={`stability stability-${verdict.stability.toLowerCase()}`}>{verdict.stability}</span>}
          <span>Version {verdict.version}</span>
        </div>
      </header>

      {isInsufficient ? (
        <section aria-label="Missing evidence">
          <h3>What is missing</h3>
          <ul className="reason-list">
            {Object.entries(verdict.gate_reasons).map(([gate, reason]) => (
              <li key={gate}><strong>{titleCase(gate)}:</strong> {reason}</li>
            ))}
            {Object.keys(verdict.gate_reasons).length === 0 &&
              verdict.scores.filter((score) => score.score === null).map((score) => (
                <li key={score.dimension}>{titleCase(score.dimension)} has no score yet.</li>
              ))}
            {verdict.confidence !== null && verdict.confidence < 0.5 &&
              !Object.values(verdict.gate_reasons).some((reason) => /confidence too low/i.test(reason)) && (
              <li>Confidence too low.</li>
            )}
          </ul>
          <p className="muted">Scores are not shown until the missing evidence is resolved.</p>
        </section>
      ) : (
        <>
          <div className="score-overview">
            <div><strong>{verdict.score?.toFixed(1) ?? "—"}</strong><span>Overall score / 100</span></div>
            <div><strong>{verdict.confidence === null ? "—" : `${Math.round(verdict.confidence * 100)}%`}</strong><span>Confidence</span></div>
          </div>

          <section aria-label="Decision gates">
            <h3>Decision gates</h3>
            <div className="gate-grid">
              {GATES.map((gate) => (
                <div className="gate" key={gate}>
                  <span className={verdict.gates[gate] === "pass" ? "gate-pass" : "gate-fail"}>
                    {verdict.gates[gate] === "pass" ? "Passed" : "Failed"}
                  </span>
                  <strong>{titleCase(gate)}</strong>
                  {verdict.gate_reasons[gate] && <small>{verdict.gate_reasons[gate]}</small>}
                </div>
              ))}
            </div>
          </section>

          <section aria-label="Dimension scores">
            <h3>Six dimensions</h3>
            <div className="dimension-list">
              {DIMENSIONS.map((dimension) => {
                const score = verdict.scores.find((item) => item.dimension === dimension);
                if (!score) return <div className="dimension-row" key={dimension}><strong>{titleCase(dimension)}</strong><span>No score</span></div>;
                return (
                  <div className="dimension-row" key={dimension}>
                    <div className="dimension-name">
                      <strong>{titleCase(dimension)}</strong>
                      <small>{score.reason || "No rationale provided."}</small>
                      <div className="evidence-list">
                        {score.evidence_ids.map((evidenceId) => {
                          const evidence = evidenceById.get(evidenceId);
                          return (
                            <span className="evidence-item" key={evidenceId}>
                              {evidence ? (
                                <a href={evidence.url} target="_blank" rel="noreferrer">
                                  <strong>{evidence.source}</strong>: {evidence.quote}
                                </a>
                              ) : (
                                <span className="evidence-missing">{evidenceId} <small>source missing</small></span>
                              )}
                              {onChallenge && (
                                <button
                                  className="text-button"
                                  type="button"
                                  onClick={async () => {
                                    const result = await onChallenge(evidenceId);
                                    const scoreChange = typeof result === "object" &&
                                      typeof result?.score_before === "number" &&
                                      typeof result.score_after === "number"
                                      ? `Score ${result.score_before.toFixed(1)} → ${result.score_after.toFixed(1)}. `
                                      : "";
                                    const confidenceChange = typeof result === "object" &&
                                      typeof result?.confidence_before === "number" &&
                                      typeof result.confidence_after === "number"
                                      ? `Confidence ${Math.round(result.confidence_before * 100)}% → ${Math.round(result.confidence_after * 100)}%. `
                                      : "";
                                    const summary = typeof result === "boolean"
                                      ? result ? "Defended" : "Removed"
                                      : result
                                        ? `${result.accepted ? "Objection accepted." : "Claim defended."} ${scoreChange}${confidenceChange}${result.reason ?? ""}`.trim()
                                        : "Challenge submitted.";
                                    setChallenged((previous) => ({
                                      ...previous,
                                      [evidenceId]: summary,
                                    }));
                                  }}
                                >
                                  Challenge
                                </button>
                              )}
                              {challenged[evidenceId] && <small role="status">{challenged[evidenceId]}</small>}
                            </span>
                          );
                        })}
                      </div>
                    </div>
                    <span className="dimension-score">{score.score === null ? "Abstained" : `${score.score.toFixed(1)} / 5`}</span>
                    <span className="dimension-confidence">{Math.round(score.confidence * 100)}% conf.</span>
                    <span className="dimension-weight">{verdict.weights[dimension] ?? 0}% weight</span>
                  </div>
                );
              })}
            </div>
          </section>

          {verdict.sensitivity.flips.length > 0 && (
            <section aria-label="What flips the verdict">
              <h3>What flips it</h3>
              <ul className="reason-list">
                {verdict.sensitivity.flips.map((flip, index) => (
                  <li key={`${flip.change}-${index}`}>{flip.change}: {flip.score.toFixed(2)} → {flip.verdict}</li>
                ))}
              </ul>
            </section>
          )}

          {verdict.verdict !== "GO" && gatesPass && verdict.what_would_make_go.length > 0 && onWhatIf && (
            <section aria-label="What would make this go">
              <button
                type="button"
                className="text-button go-options-toggle"
                aria-expanded={showGoOptions}
                onClick={() => setShowGoOptions((current) => !current)}
              >
                What would make this GO?
              </button>
              {showGoOptions && <div className="option-list">
                {verdict.what_would_make_go.slice(0, 3).map((option) => (
                  <div className="option" key={`${option.dimension}-${option.new_score}`}>
                    <span>{titleCase(option.dimension)}: {option.from_score.toFixed(1)} → {option.to_score.toFixed(1)}</span>
                    <button type="button" onClick={() => onWhatIf(option.dimension, option.new_score)}>Apply (version {verdict.version + 1})</button>
                  </div>
                ))}
              </div>}
            </section>
          )}
        </>
      )}

      <footer className="version-footer">
        Engine {verdict.versions.engine} · Rubric {verdict.versions.rubrics} · Weights {verdict.versions.profile_weights}
      </footer>
    </article>
  );
}

export function ApprovalModal({
  event,
  onDecision,
}: {
  event: StreamEvent | null;
  onDecision: (approve: boolean) => void | Promise<void>;
}) {
  if (!event) return null;
  const estimated = event.detail.estimated_cost;
  const budget = event.detail.budget;
  return (
    <div className="modal-backdrop" role="presentation">
      <section className="modal card" role="dialog" aria-modal="true" aria-labelledby="approval-title">
        <h2 id="approval-title">Approval required</h2>
        <p>Estimated cost: <strong>{typeof estimated === "number" ? `$${estimated.toFixed(2)}` : "Not provided"}</strong></p>
        <p>Budget: <strong>{typeof budget === "number" ? `$${budget.toFixed(2)}` : "Not provided"}</strong></p>
        <div className="button-row">
          <button type="button" className="primary-button" onClick={() => onDecision(true)}>Approve</button>
          <button type="button" className="secondary-button" onClick={() => onDecision(false)}>Decline</button>
        </div>
      </section>
    </div>
  );
}

export function LiveRunPanel({
  runId,
  events,
  status,
  onAnswer,
  question,
}: {
  runId: string;
  events: StreamEvent[];
  status: string;
  onAnswer?: (questionId: string, answer: string) => void | Promise<void>;
  question?: StreamEvent | null;
}) {
  const [answer, setAnswer] = useState("");
  const questionId = typeof question?.detail.question_id === "string" ? question.detail.question_id : "";
  const questionText = typeof question?.detail.question === "string" ? question.detail.question : "Please provide more detail.";
  const submitAnswer = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!questionId || !answer.trim() || !onAnswer) return;
    await onAnswer(questionId, answer.trim());
    setAnswer("");
  };
  return (
    <section className="card live-panel" aria-label="Live run panel">
      <header className="live-header"><div><p className="eyebrow">Run {runId}</p><h2>{status}</h2></div>
        {events.length > 0 && <p>Current agent: <strong>{events.at(-1)?.agent}</strong></p>}
      </header>
      <p className="cost-total">Running cost: <strong>${(events.at(-1)?.cost_usd_total ?? 0).toFixed(2)}</strong></p>
      <ol className="event-list">
        {events.map((event, index) => (
          <li key={`${event.ts}-${index}`}>
            <span className={`event-dot event-${event.type}`} />
            <div><strong>{titleCase(event.type)} · {event.agent}</strong>
              <small>{Object.entries(event.detail).map(([key, value]) => `${titleCase(key)}: ${String(value)}`).join(" · ")}</small>
            </div>
            <span>${event.cost_usd_total.toFixed(2)}</span>
          </li>
        ))}
      </ol>
      {question && onAnswer && (
        <form className="question-form" onSubmit={submitAnswer}>
          <label htmlFor="question-answer">{questionText}</label>
          <textarea id="question-answer" value={answer} onChange={(event) => setAnswer(event.target.value)} required />
          <button className="primary-button" type="submit" disabled={!answer.trim()}>Send answer</button>
        </form>
      )}
    </section>
  );
}

const emptyProfile = (userId: string): StudentProfile => ({
  user_id: userId,
  skills: [],
  hours_per_week: 10,
  weeks_available: 12,
  team_size: 1,
  compute: "laptop",
  goal: "portfolio",
  interests: [],
});

export function ProfileForm({
  profile,
  userId,
  version,
  onSave,
}: {
  profile: StudentProfile | null;
  userId: string;
  version: number;
  onSave: (profile: StudentProfile) => void | Promise<void>;
}) {
  const [form, setForm] = useState<StudentProfile>(() => profile ?? emptyProfile(userId));
  const [skillInput, setSkillInput] = useState((profile?.skills ?? []).join(", "));
  const [interestInput, setInterestInput] = useState((profile?.interests ?? []).join(", "));
  const [error, setError] = useState("");
  const update = <K extends keyof StudentProfile>(key: K, value: StudentProfile[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  useEffect(() => {
    setForm(profile ?? emptyProfile(userId));
    setSkillInput((profile?.skills ?? []).join(", "));
    setInterestInput((profile?.interests ?? []).join(", "));
  }, [profile, userId]);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const hours = Number(form.hours_per_week);
    const weeks = Number(form.weeks_available);
    const team = Number(form.team_size);
    if (!Number.isFinite(hours) || hours < 0 || !Number.isInteger(weeks) || weeks < 0 ||
      !Number.isInteger(team) || team < 1) {
      setError("Enter non-negative hours and weeks, and a team size of at least one.");
      return;
    }
    setError("");
    await onSave({
      ...form,
      user_id: userId,
      hours_per_week: hours,
      weeks_available: weeks,
      team_size: team,
      skills: skillInput.split(",").map((tag) => tag.trim()).filter(Boolean),
      interests: interestInput.split(",").map((tag) => tag.trim()).filter(Boolean),
    });
  };

  return (
    <form className="card profile-form" onSubmit={submit} noValidate>
      <header><div><p className="eyebrow">Your working profile</p><h2>Profile</h2></div><span className="version-pill">Profile version {version}</span></header>
      {error && <p className="form-error" role="alert">{error}</p>}
      <label>Skills (comma-separated tags)
        <input aria-label="Skills" value={skillInput} onChange={(event) => setSkillInput(event.target.value)} placeholder="Python, design, research" />
      </label>
      <div className="form-grid">
        <label>Hours per week
          <input type="number" min="0" step="0.5" value={form.hours_per_week} onChange={(event) => update("hours_per_week", Number(event.target.value))} />
        </label>
        <label>Weeks available
          <input type="number" min="0" step="1" value={form.weeks_available} onChange={(event) => update("weeks_available", Number(event.target.value))} />
        </label>
        <label>Team size
          <input type="number" min="1" step="1" value={form.team_size} onChange={(event) => update("team_size", Number(event.target.value))} />
        </label>
        <label>Compute
          <select value={form.compute} onChange={(event) => update("compute", event.target.value as StudentProfile["compute"])}>
            <option value="laptop">Laptop</option><option value="free_gpu">Free GPU</option><option value="paid">Paid</option>
          </select>
        </label>
        <label>Goal
          <select value={form.goal} onChange={(event) => update("goal", event.target.value as StudentProfile["goal"])}>
            <option value="startup">Startup</option><option value="portfolio">Portfolio</option><option value="course_project">Course project</option>
          </select>
        </label>
      </div>
      <label>Interests (comma-separated tags)
        <input aria-label="Interests" value={interestInput} onChange={(event) => setInterestInput(event.target.value)} placeholder="Education, climate, accessibility" />
      </label>
      <button className="primary-button" type="submit">Save profile</button>
    </form>
  );
}

export function HistoryList({
  ideas,
  onChoose,
}: {
  ideas: Idea[];
  onChoose: (id: string) => void;
}) {
  if (!ideas.length) return <p className="muted">No saved ideas yet. Validate an idea to start your history.</p>;
  return (
    <ul className="history-list">
      {ideas.map((idea) => (
        <li key={idea.id}><div><strong>{idea.title}</strong><small>{idea.source} · {new Date(idea.created_at).toLocaleDateString()}</small></div>
          <button type="button" className="secondary-button" onClick={() => onChoose(idea.id)}>Versions</button>
        </li>
      ))}
    </ul>
  );
}
