# M9 feasibility calibration v2

Version 1 passed M10's cited feasibility score directly to M11. In the 30-case baseline,
M10 returned 1.0 on every feasibility decision, including well-scoped student prototypes.

Version 2 blends the cited model score with a planning anchor when there is an identifiable
implementation analogy and the student's available team-hours cover the estimated scope.
Use a 40-hour base for a simple first release. Add bounded work packages for integrations,
specialised infrastructure, sensitive operational features, broad rollout, and access
constraints. The estimates are provisional engineering assumptions. They are not input
to M11's hard effort gate.

Require at least two non-filler title terms in a known implementation, or the single term
if the title has only one. Use a repository citation or evidence that explicitly describes
an implementation. Set the capacity anchor to 3.0 when the scope just fits, 3.5 with at least
30% margin, and 4.5 with at least twice the estimated hours. Blend 40% of the raw model score
with 60% of the anchor, round to a half point, and limit the change to two points. Preserve
the raw score, the original model confidence, the model citation, and the implementation citation.

The calibrator preserves abstention and does not increase feasibility without a relevant
implementation reference and sufficient capacity. The M10 feasibility@v1 anchors and M11 engine
remain the same. The versioned prompts digest identifies this orchestration policy.
