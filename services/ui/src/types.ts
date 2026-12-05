export type Dimension =
  | "demand_pain"
  | "competition"
  | "differentiation"
  | "feasibility"
  | "risk"
  | "learning";

export type VerdictType =
  | "GO"
  | "PIVOT"
  | "NO-GO"
  | "INSUFFICIENT_EVIDENCE";

export interface StudentProfile {
  user_id: string;
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: "laptop" | "free_gpu" | "paid";
  goal: "startup" | "portfolio" | "course_project";
  interests: string[];
}

export interface DimensionScore {
  dimension: Dimension;
  score: number | null;
  confidence: number;
  evidence_ids: string[];
  features: Record<string, number>;
  reason: string;
  rubric_version: string;
  model: string;
}

export interface EvidenceItem {
  evidence_id: string;
  card_id: string;
  quote: string;
  source: string;
  url: string;
  retrieved_at: string;
}

export interface Verdict {
  idea_id: string;
  version: number;
  run_id: string;
  verdict: VerdictType;
  stability: "STABLE" | "BORDERLINE";
  score: number | null;
  confidence: number | null;
  gates: {
    evidence: "pass" | "fail";
    feasibility: "pass" | "fail";
    risk: "pass" | "fail";
    duplicate: "pass" | "fail";
  };
  gate_reasons: Record<string, string>;
  weights: Partial<Record<Dimension, number>>;
  thresholds: Record<string, number>;
  scores: DimensionScore[];
  evidence: EvidenceItem[];
  weakest_dimension: Dimension | null;
  what_would_make_go: Array<{
    change: string;
    dimension: Dimension;
    from_score: number;
    to_score: number;
    new_score: number;
    new_verdict: "GO";
  }>;
  sensitivity: {
    runs: number;
    flipped: boolean;
    flips: Array<{ change: string; score: number; verdict: "GO" | "PIVOT" | "NO-GO" }>;
  };
  versions: Record<string, string>;
}

export interface StreamEvent {
  type:
    | "agent_started"
    | "tool_call"
    | "llm_call"
    | "spend"
    | "question"
    | "approval_needed"
    | "done"
    | "error";
  agent: string;
  detail: Record<string, unknown>;
  cost_usd_total: number;
  ts: string;
}

export interface ChallengeResult {
  accepted: boolean;
  reason: string;
  version?: number;
  verdict?: Verdict;
  dimension?: Dimension;
  score_before?: number;
  score_after?: number;
  confidence_before?: number;
  confidence_after?: number;
}

export interface Idea {
  id: string;
  title: string;
  source: string;
  created_at: string;
}
