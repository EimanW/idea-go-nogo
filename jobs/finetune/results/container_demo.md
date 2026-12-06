# CPU container demonstration

Actual HTTP responses and docker stats with read-only mounted weights.
A citation can appear in the prompt without supporting the score. The draft comparison flags mismatches.

Measured resources:
```json
{
  "sample_count": 4,
  "peak_memory_mib": 2587.648,
  "peak_cpu_cores": 7.9298,
  "request_memory_mib": 3072,
  "limit_memory_mib": 3584,
  "request_cpu_millicores": 4000,
  "limit_cpu_cores": 8
}
```

## /health — HTTP 200

```json
{
  "endpoint": "/health",
  "status": 200,
  "response": {
    "status": "ok"
  }
}
```

## /ready — HTTP 200

```json
{
  "endpoint": "/ready",
  "status": 200,
  "response": {
    "status": "ready",
    "model": "scorer-lora@v1"
  }
}
```

## /score — HTTP 200

```json
{
  "endpoint": "/score",
  "request": {
    "rubric": "competition@v1",
    "dimension": "competition",
    "idea": {
      "title": "Deadline planner variant 6",
      "description": "A focused productivity project for a student team, with a pilot for one campus cohort."
    },
    "profile": {
      "hours_per_week": 16,
      "weeks_available": 8,
      "team_size": 4,
      "skills": [
        "JavaScript"
      ],
      "goal": "course_project"
    },
    "evidence": [
      {
        "evidence_id": "card_0035#c0",
        "source": "producthunt",
        "quote": "demand_pain: one vague complaint; competition: several strong substitutes; risk: no legal, privacy, safety or platform-dependency concern",
        "url": "https://www.producthunt.com/",
        "synthetic": true
      },
      {
        "evidence_id": "card_0035#c1",
        "source": "hackernews",
        "quote": "differentiation: clear niche-specific workflow; feasibility: small scope using familiar tools; risk: no legal, privacy, safety or platform-dependency concern",
        "url": "https://news.ycombinator.com/",
        "synthetic": true
      },
      {
        "evidence_id": "card_0035#c2",
        "source": "github",
        "quote": "risk: no legal, privacy, safety or platform-dependency concern",
        "url": "https://github.com/",
        "synthetic": true
      }
    ]
  },
  "status": 200,
  "elapsed_seconds": 3.006296499996097,
  "response": {
    "score": 2.0,
    "confidence": 0.7,
    "evidence_ids": [
      "card_0035#c0"
    ],
    "reason": "several strong substitutes",
    "rubric_version": "competition@v1",
    "model": "scorer-lora@v1"
  },
  "draft_label": {
    "score": 2.0,
    "confidence": 0.7,
    "evidence_ids": [
      "card_0035#c0"
    ],
    "reason": "several strong substitutes"
  },
  "citations_match_draft": true
}
```

## /score — HTTP 200

```json
{
  "endpoint": "/score",
  "request": {
    "rubric": "demand_pain@v1",
    "dimension": "demand_pain",
    "idea": {
      "title": "Repair exchange variant 3",
      "description": "A focused sustainability project for a student team, with a pilot for one campus cohort."
    },
    "profile": {
      "hours_per_week": 4,
      "weeks_available": 12,
      "team_size": 3,
      "skills": [
        "Python",
        "SQL"
      ],
      "goal": "portfolio"
    },
    "evidence": [
      {
        "evidence_id": "card_0050#c0",
        "source": "reddit",
        "quote": "demand_pain: recurring pain reported by several users; competition: few direct alternatives for this niche; differentiation: a clear gap that existing products do not address",
        "url": "https://www.reddit.com/",
        "synthetic": true
      },
      {
        "evidence_id": "card_0050#c1",
        "source": "producthunt",
        "quote": "differentiation: a clear gap that existing products do not address; feasibility: impossible within stated resources but progressing toward major hardware and expertise gaps",
        "url": "https://www.producthunt.com/",
        "synthetic": true
      },
      {
        "evidence_id": "card_0050#c2",
        "source": "hackernews",
        "quote": "differentiation: a clear gap that existing products do not address; risk: high sensitive-data and payment exposure but progressing toward several unresolved privacy risks; learning: limited practice of existing skills but progressing toward useful practice in testing and deployment",
        "url": "https://news.ycombinator.com/",
        "synthetic": true
      }
    ]
  },
  "status": 200,
  "elapsed_seconds": 3.5466794590029167,
  "response": {
    "score": 3.0,
    "confidence": 0.7,
    "evidence_ids": [
      "card_0050#c2"
    ],
    "reason": "recurring pain reported by several users",
    "rubric_version": "demand_pain@v1",
    "model": "scorer-lora@v1"
  },
  "draft_label": {
    "score": 3.0,
    "confidence": 0.7,
    "evidence_ids": [
      "card_0050#c0"
    ],
    "reason": "recurring pain reported by several users"
  },
  "citations_match_draft": false
}
```
