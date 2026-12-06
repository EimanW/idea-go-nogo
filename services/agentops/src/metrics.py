from collections import Counter, defaultdict
from html import escape

from schemas import TraceRecord, Verdict

from .trace import TraceStore


def recent_runs(store: TraceStore, limit: int = 250) -> list[list[TraceRecord]]:
    paths = sorted(store.root.glob("*.jsonl"), key=lambda path: path.stat().st_mtime, reverse=True)
    return [store.read(path.stem) for path in paths[:limit]]


class AgentMetrics:
    def __init__(self, runs: list[list[TraceRecord]]) -> None:
        self.latencies: dict[str, list[float]] = defaultdict(list)
        self.verdicts: Counter[str] = Counter()
        self.fallbacks: Counter[str] = Counter()
        self.cost = 0.0
        self.approvals = 0
        self.approved = 0
        self.blocked = 0
        self.cache_hits = 0
        self.cache_lookups = 0
        self.completed_runs = 0
        self.verdict_count = 0
        for run in runs:
            if not run:
                continue
            completed = next(
                (row for row in run if row.agent == "supervisor" and row.output.get("status") == "completed"),
                None,
            )
            if completed is not None:
                self.completed_runs += 1
            seen: set[str] = set()
            for row in run:
                if row.latency_ms is not None:
                    self.latencies[row.agent].append(row.latency_ms / 1000)
                if row.output.get("fallback") is True:
                    self.fallbacks[row.agent] += 1
                if row.output.get("blocked_injection") is True or row.output.get("blocked_input") is True:
                    self.blocked += 1
                if row.output.get("status") == "awaiting_approval":
                    self.approvals += 1
                if row.output.get("approval") is True:
                    self.approved += 1
                if row.output.get("cache_lookup") is True or row.cache_hit:
                    self.cache_lookups += 1
                    self.cache_hits += int(row.cache_hit)
                entry = row.output.get("case_verdict")
                if completed is not None and isinstance(entry, dict):
                    verdict = Verdict.model_validate(entry)
                    if verdict.idea_id not in seen:
                        seen.add(verdict.idea_id)
                        self.verdicts[verdict.verdict] += 1
            if completed is not None:
                self.verdict_count += len(seen)
                self.cost += sum(row.cost_usd or 0 for row in run if row.ts <= completed.ts)

    @property
    def cost_per_verdict(self) -> float:
        return self.cost / max(self.verdict_count, 1)

    @property
    def cache_hit_rate(self) -> float:
        return self.cache_hits / max(self.cache_lookups, 1)

    def prometheus(self) -> str:
        values = {
            "completed_runs": self.completed_runs, "verdicts": self.verdict_count,
            "cost_per_verdict_usd": self.cost_per_verdict, "cache_hit_rate": self.cache_hit_rate,
            "approvals_requested": self.approvals, "approvals_granted": self.approved,
            "blocked_injections": self.blocked,
        }
        lines = []
        for metric, value in values.items():
            name = f"idea_orchestration_{metric}"
            lines.extend([f"# TYPE {name} gauge", f"{name} {value}"])
        for agent, latencies in sorted(self.latencies.items()):
            label = agent.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            name = "idea_orchestration_latency_seconds"
            lines += [f'{name}{{agent="{label}"}} {sum(latencies) / len(latencies)}',
                      f'idea_orchestration_calls{{agent="{label}"}} {len(latencies)}']
        for agent, count in sorted(self.fallbacks.items()):
            label = agent.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            lines.append(f'idea_orchestration_fallbacks{{agent="{label}"}} {count}')
        return "\n".join(lines) + "\n"

    def dashboard(self, drift_html: str) -> str:
        rows = "".join(
            f"<tr><th scope='row'>{escape(agent)}</th><td>{len(times)}</td>"
            f"<td>{sum(times) / len(times):.2f} s</td><td>{self.fallbacks[agent]}</td></tr>"
            for agent, times in sorted(self.latencies.items())
        )
        fallback_rows = "".join(
            f"<tr><th scope='row'>{escape(agent)}</th><td>0</td><td>—</td><td>{count}</td></tr>"
            for agent, count in sorted(self.fallbacks.items()) if agent not in self.latencies
        )
        return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Orchestration operations</title>
<style>
:root {{color-scheme:light; font:16px system-ui; color:#192824; background:#f5f7f4}}
main {{max-width:940px;margin:auto;padding:clamp(1rem,5vw,3rem)}}
h1 {{font-size:clamp(1.8rem,4vw,2.8rem);margin-bottom:.5rem}}
h2 {{margin-top:2rem}} p {{color:#445953}} dl {{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:.75rem}}
dl div {{padding:1rem;background:white;border:1px solid #d6e0da;border-radius:.5rem}}
dt {{font-size:.9rem;color:#445953}} dd {{font-size:1.45rem;font-weight:650;margin:.35rem 0 0}}
table {{width:100%;border-collapse:collapse;background:white}} th,td {{text-align:left;padding:.65rem;border-bottom:1px solid #d6e0da}}
ul {{padding-left:1.25rem}}
</style></head>
<body><main><h1>Orchestration operations</h1>
<p>Activity from up to 250 recent run traces.</p>
<dl>
<div><dt>Completed verdicts</dt><dd>{self.verdict_count}</dd></div>
<div><dt>Cost per verdict</dt><dd>${self.cost_per_verdict:.4f}</dd></div>
<div><dt>Cache hit rate</dt><dd>{self.cache_hit_rate:.1%}</dd></div>
<div><dt>Approvals granted</dt><dd>{self.approved} / {self.approvals}</dd></div>
<div><dt>Blocked injections and inputs</dt><dd>{self.blocked}</dd></div>
</dl>
<h2>Agent activity</h2>
<table><thead><tr><th>Agent</th><th>Calls</th><th>Mean call latency</th><th>Fallbacks</th></tr></thead>
<tbody>{rows}{fallback_rows}</tbody></table>
<h2>Ingestion drift</h2>{drift_html}
</main></body></html>"""
