import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { api, ApiError, streamRunEvents } from "./api";
import {
  ApprovalModal,
  HistoryList,
  LiveRunPanel,
  ProfileForm,
  VerdictCard,
} from "./components";
import type {
  Dimension,
  Idea,
  StudentProfile,
  StreamEvent,
  Verdict,
} from "./types";

type Screen = "discover" | "validate" | "profile" | "history";
type AuthMode = "login" | "register";

interface RunReply {
  run_id: string;
  cache_hit?: boolean;
}

function isVerdict(value: unknown): value is Verdict {
  return typeof value === "object" && value !== null &&
    "verdict" in value && "scores" in value && "gates" in value;
}

function getRunVerdict(value: unknown): Verdict | null {
  if (isVerdict(value)) return value;
  if (typeof value === "object" && value !== null && "verdict" in value) {
    const nested = (value as { verdict?: unknown }).verdict;
    return isVerdict(nested) ? nested : null;
  }
  return null;
}

function resultItems(value: unknown): Array<Record<string, unknown>> {
  if (Array.isArray(value)) return value.filter(
    (item): item is Record<string, unknown> => typeof item === "object" && item !== null,
  );
  if (typeof value === "object" && value !== null && "ideas" in value &&
    Array.isArray((value as { ideas: unknown }).ideas)) {
    return (value as { ideas: unknown[] }).ideas.filter(
      (item): item is Record<string, unknown> => typeof item === "object" && item !== null,
    );
  }
  return [];
}

export default function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem("idea-token") ?? "");
  const [userId, setUserId] = useState("");
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [screen, setScreen] = useState<Screen>("discover");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [profileVersion, setProfileVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [niche, setNiche] = useState("");
  const [ideaTitle, setIdeaTitle] = useState("");
  const [ideaText, setIdeaText] = useState("");
  const [runId, setRunId] = useState("");
  const [runStatus, setRunStatus] = useState("");
  const [runInProgress, setRunInProgress] = useState(false);
  const [runResult, setRunResult] = useState<unknown>(null);
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [questions, setQuestions] = useState<StreamEvent[]>([]);
  const [approval, setApproval] = useState<StreamEvent | null>(null);
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [selectedIdea, setSelectedIdea] = useState("");
  const [versions, setVersions] = useState<Array<{ version: number; text: string; created_at: string }>>([]);
  const [compareA, setCompareA] = useState("");
  const [compareB, setCompareB] = useState("");
  const [comparison, setComparison] = useState<Awaited<ReturnType<typeof api.compare>> | null>(null);
  const [selectedVerdict, setSelectedVerdict] = useState<Verdict | null>(null);
  const streamControllerRef = useRef<AbortController | null>(null);
  const runStartInFlightRef = useRef(false);

  const reportError = (reason: unknown) => {
    setError(reason instanceof ApiError ? reason.message : reason instanceof Error ? reason.message : "Something went wrong.");
  };
  const clearMessages = () => {
    setError("");
    setNotice("");
  };

  useEffect(() => {
    if (!token) return;
    let active = true;
    void (async () => {
      try {
        const identity = await api.whoami(token);
        const result = await api.getProfile(token);
        if (!active) return;
        setUserId(identity.user_id);
        setProfile(result.profile);
        setProfileVersion(result.profile_version);
      } catch (reason) {
        if (reason instanceof ApiError && reason.status === 404) {
          try {
            const identity = await api.whoami(token);
            if (active) setUserId(identity.user_id);
          } catch (identityError) {
            if (active) {
              reportError(identityError);
              logout();
            }
          }
        } else if (active) {
          reportError(reason);
          if (reason instanceof ApiError && reason.status === 401) logout();
        }
      }
    })();
    return () => { active = false; };
  }, [token]);

  useEffect(() => {
    if (!token || !runId) return;
    const controller = new AbortController();
    streamControllerRef.current = controller;
    setEvents([]);
    setQuestions([]);
    setApproval(null);
    setRunResult(null);
    setRunStatus("Connecting");
    void streamRunEvents(token, runId, controller.signal, (event) => {
      setEvents((previous) => [...previous, event]);
      setRunStatus(
        event.type === "done"
          ? (typeof event.detail.status === "string" ? event.detail.status : "Completed")
          : event.type === "error"
            ? "Error"
            : event.type === "question"
              ? "Awaiting answer"
            : event.type === "approval_needed"
              ? "Awaiting approval"
              : "Running",
      );
      if (event.type === "question") setQuestions((previous) => [...previous, event]);
      if (event.type === "approval_needed") setApproval(event);
      if (event.type === "done" || event.type === "error") setRunInProgress(false);
    }).then(async () => {
      if (controller.signal.aborted) return;
      const run = await api.getRun(token, runId);
      setRunResult(run.result);
      setRunStatus(run.status);
      if (run.kind === "validate") {
        const list = await api.ideas(token);
        setIdeas(list);
      }
      setRunInProgress(false);
    }).catch((reason: unknown) => {
      if (!controller.signal.aborted) {
        reportError(reason);
        setRunStatus("Connection error");
        setRunInProgress(false);
      }
    });
    return () => {
      controller.abort();
      if (streamControllerRef.current === controller) {
        streamControllerRef.current = null;
      }
    };
  }, [token, runId]);

  const verdictFromRun = useMemo(() => getRunVerdict(runResult), [runResult]);
  const discoveryIdeas = useMemo(() => resultItems(runResult), [runResult]);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    clearMessages();
    setBusy(true);
    try {
      const result = authMode === "register"
        ? await api.register(email, password)
        : await api.login(email, password);
      sessionStorage.setItem("idea-token", result.access_token);
      setToken(result.access_token);
      setNotice("You are signed in.");
    } catch (reason) {
      reportError(reason);
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    sessionStorage.removeItem("idea-token");
    setToken("");
    setUserId("");
    setProfile(null);
    setProfileVersion(0);
    streamControllerRef.current?.abort();
    streamControllerRef.current = null;
    runStartInFlightRef.current = false;
    setRunInProgress(false);
    setRunId("");
    setRunResult(null);
    setEvents([]);
    setIdeas([]);
    setSelectedVerdict(null);
    setNotice("You have signed out.");
  }

  async function saveProfile(value: StudentProfile) {
    if (!token) return;
    clearMessages();
    try {
      const result = await api.putProfile(token, value);
      setProfile(result.profile);
      setProfileVersion(result.profile_version);
      setNotice("Profile saved.");
    } catch (reason) {
      reportError(reason);
    }
  }

  async function beginRun(reply: RunReply, label: string) {
    streamControllerRef.current?.abort();
    streamControllerRef.current = null;
    setRunId(reply.run_id);
    setRunStatus("Queued");
    setRunInProgress(true);
    setRunResult(null);
    setSelectedVerdict(null);
    setNotice(`${label}${reply.cache_hit ? " · cache hit" : ""}`);
  }

  async function discover(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || runInProgress || runStartInFlightRef.current) return;
    runStartInFlightRef.current = true;
    clearMessages();
    setBusy(true);
    try {
      const result = await api.discover(token, niche.trim() || "Explore ideas");
      await beginRun(result, "Discovery started.");
    } catch (reason) {
      reportError(reason);
    } finally {
      setBusy(false);
      runStartInFlightRef.current = false;
    }
  }

  async function validate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || runInProgress || runStartInFlightRef.current) return;
    runStartInFlightRef.current = true;
    clearMessages();
    setBusy(true);
    try {
      const result = await api.validate(
        token,
        ideaText.trim(),
        ideaTitle.trim() || "My idea",
        selectedIdea || undefined,
      );
      await beginRun(result, "Validation started.");
    } catch (reason) {
      reportError(reason);
    } finally {
      setBusy(false);
      runStartInFlightRef.current = false;
    }
  }

  async function answerQuestion(questionId: string, answer: string) {
    if (!token || !runId) return;
    try {
      const result = await api.answer(token, runId, questionId, answer);
      if (!result.accepted) throw new Error("The answer was not accepted.");
      setQuestions((previous) => previous.slice(1));
      setRunStatus("Running");
      setNotice("Answer sent.");
    } catch (reason) {
      reportError(reason);
    }
  }

  async function decideApproval(approve: boolean) {
    if (!token || !runId) return;
    try {
      await api.approve(token, runId, approve);
      setApproval(null);
      setNotice(approve ? "Approval recorded." : "Step declined.");
    } catch (reason) {
      reportError(reason);
    }
  }

  async function applyWhatIf(dimension: Dimension, newScore: number) {
    const current = selectedVerdict ?? verdictFromRun;
    if (!token || !current) return;
    clearMessages();
    try {
      const result = await api.whatif(token, current.idea_id, dimension, newScore);
      setSelectedVerdict(result.verdict);
      if (screen === "validate") setRunResult(result.verdict);
      setNotice(`Version ${result.version} created.`);
    } catch (reason) {
      console.error("What-if request failed", reason);
      reportError(reason);
    }
  }

  async function challenge(claimId: string) {
    const current = selectedVerdict ?? verdictFromRun;
    if (!token || !current) return undefined;
    clearMessages();
    try {
      const result = await api.challenge(token, current.idea_id, claimId);
      if (result.accepted && result.verdict) {
        setSelectedVerdict(result.verdict);
        if (screen === "validate") setRunResult(result.verdict);
      }
      setNotice(
        result.accepted
          ? result.version
            ? `Version ${result.version} created.`
            : "Objection accepted by the critic."
          : "Claim defended by the critic.",
      );
      return result;
    } catch (reason) {
      console.error("Challenge request failed", reason);
      reportError(reason);
      return undefined;
    }
  }

  async function loadIdeas() {
    if (!token) return;
    try {
      setIdeas(await api.ideas(token));
    } catch (reason) {
      reportError(reason);
    }
  }

  async function loadVersions(ideaId: string) {
    if (!token) return;
    setSelectedIdea(ideaId);
    try {
      setVersions(await api.versions(token, ideaId));
    } catch (reason) {
      reportError(reason);
    }
  }

  async function compareIdeas() {
    if (!token || !compareA || !compareB || compareA === compareB) {
      setError("Choose two different ideas to compare.");
      return;
    }
    try {
      setComparison(await api.compare(token, compareA, compareB));
    } catch (reason) {
      reportError(reason);
    }
  }

  if (!token) {
    return (
      <main className="auth-page">
        <form className="card auth-card" onSubmit={(event) => void authenticate(event)}>
          <p className="eyebrow">IDEA GO/NO-GO</p>
          <h1>{authMode === "login" ? "Welcome back" : "Create your account"}</h1>
          <p className="muted">Make evidence-led decisions about your next idea.</p>
          {error && <p className="form-error" role="alert">{error}</p>}
          <label>Email<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <label>Password<input type="password" autoComplete={authMode === "login" ? "current-password" : "new-password"} minLength={8} required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          <button type="submit" className="primary-button" disabled={busy}>{busy ? "Please wait…" : authMode === "login" ? "Log in" : "Register"}</button>
          <button type="button" className="text-button centered" onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}>
            {authMode === "login" ? "Create an account" : "I already have an account"}
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="#" onClick={(event) => { event.preventDefault(); setScreen("discover"); }}>idea<span>go/no-go</span></a>
        <nav aria-label="Main navigation">
          {([
            ["discover", "Discover"],
            ["validate", "Validate"],
            ["profile", "Profile"],
            ["history", "History"],
          ] as const).map(([id, label]) => (
            <button type="button" className={screen === id ? "nav-active" : ""} key={id}
              onClick={() => { setScreen(id); if (id === "history") void loadIdeas(); }}>{label}</button>
          ))}
        </nav>
        <button type="button" className="secondary-button logout-button" onClick={logout}>Log out</button>
      </header>

      <section className="content">
        {error && <div className="alert alert-error" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}>×</button></div>}
        {notice && <div className="alert alert-success" role="status">{notice}<button aria-label="Dismiss message" onClick={() => setNotice("")}>×</button></div>}

        {screen === "profile" && (
          <section className="page-section">
            {userId
              ? <ProfileForm profile={profile} userId={userId} version={profileVersion} onSave={saveProfile} />
              : <p className="muted" role="status">Loading your account…</p>}
          </section>
        )}

        {screen === "discover" && (
          <section className="page-section">
            <div className="page-intro"><p className="eyebrow">Find opportunities</p><h1>Discover ideas</h1><p>Explore evidence-backed opportunities shaped around your profile.</p></div>
            <form className="card action-form" onSubmit={(event) => void discover(event)}>
              <label>Optional niche<input value={niche} onChange={(event) => setNiche(event.target.value)} placeholder="e.g. tools for first-generation students" /></label>
              <button type="submit" className="primary-button" disabled={busy || runInProgress}>{busy ? "Starting…" : "Discover ideas"}</button>
            </form>
            {runId && <LiveRunPanel runId={runId} events={events} status={runStatus} />}
            {discoveryIdeas.length > 0 ? (
              <section className="idea-results" aria-label="Ranked ideas">
                <h2>Ranked ideas</h2>
                {discoveryIdeas.map((idea, index) => {
                  const verdict = getRunVerdict(idea);
                  const title = String(idea.name ?? idea.title ?? `Idea ${index + 1}`);
                  const reason = String(idea.summary ?? idea.reason ?? "Open the verdict to review the available evidence.");
                  const verdictLabel = verdict?.verdict ??
                    (typeof idea.verdict === "string" ? idea.verdict : "Review");
                  return <button className="idea-result card" type="button" key={String(idea.id ?? index)} onClick={() => verdict && setSelectedVerdict(verdict)}>
                    <span className="rank">#{index + 1}</span><span className="idea-result-copy"><strong>{title}</strong><small>{reason}</small></span>
                    <span className={`badge badge-${verdictLabel.toLowerCase().replaceAll("_", "-")}`}>{verdictLabel}</span>
                  </button>;
                })}
              </section>
            ) : verdictFromRun ? (
              <section className="idea-results" aria-label="Ranked ideas">
                <h2>Ranked ideas</h2>
                <button className="idea-result card" type="button" onClick={() => setSelectedVerdict(verdictFromRun)}>
                  <span className="rank">#1</span><span className="idea-result-copy"><strong>Suggested idea</strong><small>{verdictFromRun.scores.find((item) => item.reason)?.reason ?? "Review the verdict details and evidence."}</small></span>
                  <span className={`badge badge-${verdictFromRun.verdict.toLowerCase().replaceAll("_", "-")}`}>{verdictFromRun.verdict}</span>
                </button>
              </section>
            ) : null}
          </section>
        )}

        {screen === "validate" && (
          <section className="page-section">
            <div className="page-intro"><p className="eyebrow">Test your assumptions</p><h1>Validate an idea</h1><p>Follow the run, answer clarifying questions, and review the verdict.</p></div>
            <form className="card validate-form" onSubmit={(event) => void validate(event)}>
              <label>Idea title<input required maxLength={500} value={ideaTitle} onChange={(event) => setIdeaTitle(event.target.value)} placeholder="A study planner for…" /></label>
              <label>Describe your idea<textarea required minLength={1} maxLength={20000} rows={5} value={ideaText} onChange={(event) => setIdeaText(event.target.value)} placeholder="What are you building, for whom, and what problem does it solve?" /></label>
              {ideas.length > 0 && <label>Continue an existing idea (optional)
                <select value={selectedIdea} onChange={(event) => setSelectedIdea(event.target.value)}><option value="">Create a new idea</option>{ideas.map((idea) => <option value={idea.id} key={idea.id}>{idea.title}</option>)}</select>
              </label>}
              <button type="submit" className="primary-button" disabled={busy || runInProgress || !ideaText.trim()}>{busy ? "Starting…" : "Validate idea"}</button>
            </form>
            {runId && <LiveRunPanel runId={runId} events={events} status={runStatus} question={questions[0]} onAnswer={answerQuestion} />}
            {(selectedVerdict || verdictFromRun) && <VerdictCard
              verdict={selectedVerdict ?? verdictFromRun!}
              onWhatIf={(dimension, score) => void applyWhatIf(dimension, score)}
              onChallenge={(claimId) => challenge(claimId)}
            />}
          </section>
        )}

        {screen === "history" && (
          <section className="page-section">
            <div className="page-intro"><p className="eyebrow">Your work</p><h1>History & comparison</h1><p>Review saved ideas, versions, and dimension-by-dimension results.</p></div>
            <div className="card history-card">
              <h2>Past ideas</h2>
              <HistoryList ideas={ideas} onChoose={(id) => void loadVersions(id)} />
              {versions.length > 0 && <section className="versions"><h3>Versions</h3>{versions.map((version) => <details key={version.version}><summary>Version {version.version} · {new Date(version.created_at).toLocaleString()}</summary><p>{version.text}</p></details>)}</section>}
            </div>
            <section className="card comparison-card">
              <h2>Compare two ideas</h2>
              <div className="compare-controls">
                <label>First idea<select value={compareA} onChange={(event) => setCompareA(event.target.value)}><option value="">Choose idea</option>{ideas.map((idea) => <option key={idea.id} value={idea.id}>{idea.title}</option>)}</select></label>
                <label>Second idea<select value={compareB} onChange={(event) => setCompareB(event.target.value)}><option value="">Choose idea</option>{ideas.map((idea) => <option key={idea.id} value={idea.id}>{idea.title}</option>)}</select></label>
                <button className="primary-button" type="button" onClick={() => void compareIdeas()}>Compare</button>
              </div>
              {comparison && <div className="table-scroll"><table><thead><tr><th>Dimension</th><th>{ideas.find((idea) => idea.id === comparison.idea_a.id)?.title ?? "Idea A"}</th><th>{ideas.find((idea) => idea.id === comparison.idea_b.id)?.title ?? "Idea B"}</th></tr></thead>
                <tbody>{Object.entries(comparison.dimensions).map(([dimension, scores]) => <tr key={dimension}><th>{dimension.replaceAll("_", " ")}</th><td>{scores.a ?? "—"}</td><td>{scores.b ?? "—"}</td></tr>)}</tbody></table></div>}
            </section>
          </section>
        )}
      </section>

      {selectedVerdict && screen === "discover" && <div className="modal-backdrop" role="presentation" onClick={() => setSelectedVerdict(null)}>
        <div className="verdict-dialog" role="dialog" aria-modal="true" aria-label="Idea verdict" onClick={(event) => event.stopPropagation()}>
          <button className="close-dialog" type="button" aria-label="Close verdict" onClick={() => setSelectedVerdict(null)}>×</button>
          <VerdictCard verdict={selectedVerdict} ideaTitle="Suggested idea" />
        </div>
      </div>}
      <ApprovalModal event={approval} onDecision={(approve) => decideApproval(approve)} />
    </main>
  );
}
