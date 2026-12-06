"""Author 60 rubric drafts from natural evidence in ten unseen domains."""

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from src.core import DIMS, abstain, messages_for, validate_prediction

# Three independent synthetic cards per idea. Each draft points to its supporting
# cards by index. A missing draft means that this dimension has no support.
CASES = [
    (
        "Agriculture",
        "Orchard frost relay",
        "When the temperature dips, a grower gets a text from a neighbor's weather station.",
        [
            "Three growers have lost blossoms in two winters. One already has an SMS alert from a free weather app.",
            "Existing apps cover township forecasts but miss single-orchard sensors. Our borrowed sensor only reports once per hour.",
            "No customer data besides a phone number is retained. Wiring the station teaches the student the embedded networking they want to demonstrate.",
        ],
        [
            (4, [0], "Repeated crop loss supports real demand."),
            (2, [0, 1], "Free alerts already address part of the need."),
            (3.5, [1], "Orchard-level readings fill part of the coverage gap."),
            (2.5, [1], "An hourly dependency may miss useful alert windows."),
            (4, [2], "Only a phone number creates a modest privacy obligation."),
            (
                5,
                [2],
                "The student wants embedded networking and can show the working relay.",
            ),
        ],
    ),
    (
        "Museum conservation",
        "Light log for small collections",
        "A gallery volunteer wants to compare a month's light exposure across cases. The first deliverable is a file import and plot.",
        [
            "The conservator checks exposure every week and keeps two inconsistent spreadsheets.",
            "Three collections packages already chart light exposure. Only the expensive one can import our logger file unmodified.",
            "A maintainer imported a sample file in 20 minutes with an existing parser. The dataset has no people in it and the parser runs offline.",
        ],
        [
            (3.5, [0], "Weekly manual reconciliation is a recurring issue."),
            (2.5, [1], "Several tools already solve the core task."),
            (3, [1], "Affordable native logger import addresses a narrow gap."),
            (
                5,
                [2],
                "The working import and tiny offline scope leave room in the profile.",
            ),
            (
                5,
                [2],
                "Offline parsing of non-personal sensor data avoids the identified exposures.",
            ),
            None,
        ],
    ),
    (
        "Maritime logistics",
        "Berth window board",
        "Display marina arrivals against berth availability. The student hopes to replace the handover whiteboard.",
        [
            "A skipper praised the idea, though the harbor master says the current radio handover works most days.",
            "Two scheduling suites bundle this feature. Neither can display the nonprofit marina's tidal access rule.",
            "The only live position feed requires a commercial contract. The demo would support the student practicing time-series visualization.",
        ],
        [
            (
                1.5,
                [0],
                "One positive report conflicts with the operator's limited need.",
            ),
            (2.5, [1], "Two suites are viable substitutes."),
            (3.5, [1], "The tidal access rule is a useful specialty."),
            (1.5, [2], "The live data contract is beyond the proposed pilot."),
            (2, [2], "The sole feed creates substantial platform dependency."),
            (4, [2], "The prototype practices an intended visualization skill."),
        ],
    ),
    (
        "Disaster recovery",
        "Debris collection route sheet",
        "Generate printable pickup routes after a storm using publicly listed road closures and fictional training addresses.",
        [
            "A drill coordinator saw three crews duplicate a route. The real emergency personnel were not interviewed.",
            "Printed route sheets exist, while current apps focus on live dispatch and require connectivity.",
            "A basic route generator ran with fake addresses. One closure feed has unspecified reuse terms and can go offline.",
        ],
        [
            (
                3,
                [0],
                "Duplicate effort occurred in a drill with no field corroboration.",
            ),
            (
                3.5,
                [1],
                "Existing print and dispatch options cover only parts of the workflow.",
            ),
            (3.5, [1], "Offline exercise handouts bridge a documented workflow gap."),
            (4, [2], "A prototype already runs, with one dependency to address."),
            (2.5, [2], "Public-feed terms and availability are unresolved."),
            None,
        ],
    ),
    (
        "Astronomy",
        "Night-sky observation ledger",
        "Observers share a digest of which targets were visible from the observatory. The pilot reads one exported log.",
        [
            "The club already uses a shared spreadsheet and reports no missing observations or handover issues.",
            "Two free astronomy tools offer a shared export and the same digest; the proposal only changes colors.",
            "One CSV script creates a demo in an evening. Logs identify no people, the program runs offline, and the student has built this parser twice.",
        ],
        [
            (0, [0], "The users describe no existing problem."),
            (0.5, [1], "Free products already reproduce the workflow."),
            (0.5, [1], "Color changes add little practical distinction."),
            (5, [2], "A working local parser fits the small scope with margin."),
            (5, [2], "Non-personal offline data avoids the cited risks."),
            (1, [2], "The work repeats a familiar exercise."),
        ],
    ),
    (
        "Textile manufacturing",
        "Bobbin change notebook",
        "Operators dictate why a loom stopped. The project turns notes into a searchable shift log.",
        [
            "Two supervisors track stops in paper notebooks and spend an hour a week reconciling terminology.",
            "Factory dashboards store downtime but do not capture notes offline; one team says its paper index is adequate.",
            "Voice clips identify staff and no consent process exists. A text-only local prototype is possible in the available time.",
        ],
        [
            (4, [0], "Two teams report a weekly manual burden."),
            (3, [1], "Dashboards and paper are meaningful alternatives."),
            (3, [1], "Offline searchable notes provide a narrow workflow change."),
            (
                3,
                [2],
                "A simpler text pilot is feasible while the voice scope needs work.",
            ),
            (1.5, [2], "Identifiable audio lacks a consent plan."),
            None,
        ],
    ),
    (
        "Theatre production",
        "Prop handoff cue cards",
        "Print a small deck that shows who hands each prop to whom when the scene changes.",
        [
            "Directors at three independent troupes describe repeated missed handoffs and offer to trial this at rehearsal.",
            "Production tools list props by scene, but none reviewed supports a printed handoff chain for two people.",
            "A volunteer generated a printout from sample cues offline. The student wants to learn accessible print design and can show the deck in a portfolio.",
        ],
        [
            (
                5,
                [0],
                "Independent troupes report recurring pain and commit to a pilot.",
            ),
            (4.5, [1], "Nearby tools lack the core handoff function."),
            (5, [1], "The review identifies an unmet printable handoff workflow."),
            (5, [2], "A working offline printout leaves room within the small scope."),
            (
                4.5,
                [2],
                "Offline sample cues expose little, although rehearsal data could differ.",
            ),
            (5, [2], "The deliverable demonstrates the sought print design skill."),
        ],
    ),
    (
        "Archives",
        "Map index for historic recordings",
        "Mark a broad geographic region next to recordings so archivists can discover local collections.",
        [
            "Several archivists report repeated searches that return uncategorized recordings, but public use remains unclear.",
            "Two catalogs offer map filters. Their region tags can be reused, though neither handles historical place aliases.",
            "Some tapes contain private locations and music rights are unresolved. Initial metadata entry fits one week but alias reconciliation is still manual.",
        ],
        [
            (
                3.5,
                [0],
                "Multiple staff report recurring problems, with no evidence of public demand.",
            ),
            (2.5, [1], "Two competitors already support maps."),
            (3.5, [1], "Handling historical aliases fills a specific gap."),
            (3, [2], "Manual alias reconciliation constrains a modest first release."),
            (1, [2], "Privacy and rights exposures lack resolution."),
            None,
        ],
    ),
    (
        "Civil infrastructure",
        "Bridge joint photo sorter",
        "Sort photos by inspection campaign for an engineering class. It is a browsing aid, not a condition rating tool.",
        [
            "The course assistant reports that students often cannot match photos to their inspection day.",
            "File managers already group by date, though scans do not carry consistent timestamps.",
            "Only synthetic photos are allowed. The student has used the toolkit before and wants to practice metadata extraction with instructor feedback.",
        ],
        [
            (3, [0], "The assistant reports a recurring class workflow problem."),
            (2, [1], "Existing file managers are strong partial substitutes."),
            (2.5, [1], "Inconsistent dates leave room for a limited improvement."),
            None,
            (
                5,
                [2],
                "Synthetic material and no condition decisions minimize exposure.",
            ),
            (4, [2], "The student can practice an intended skill with feedback."),
        ],
    ),
    (
        "Culinary research",
        "Shelf-stable batch notebook",
        "Record ingredient lots for a research kitchen's classroom experiments and export reproducible recipes.",
        [
            "One instructor requested batch tracking after two inconsistent recipes. Other kitchens have not been interviewed.",
            "Two inventory tools already track lots, but neither links them to classroom recipe revisions.",
            "The proposed spreadsheet import is familiar. No note mentions whether the pilot handles allergy advice, addresses, or external services.",
        ],
        [
            (
                2.5,
                [0],
                "One user reports repeated failures without independent corroboration.",
            ),
            (2.5, [1], "Existing inventory tools cover lot tracking."),
            (
                3.5,
                [1],
                "Recipe revision links give the project a distinct teaching workflow.",
            ),
            (4, [2], "A familiar spreadsheet import keeps scope manageable."),
            None,
            None,
        ],
    ),
]


def build():
    sources = ("github", "reddit", "hackernews")
    urls = {
        "github": "https://github.com/",
        "reddit": "https://www.reddit.com/",
        "hackernews": "https://news.ycombinator.com/",
    }
    rows = []
    for i, (domain, title, description, quotes, drafts) in enumerate(CASES):
        idea_id = f"ood_{i:04d}"
        idea = {"title": title, "description": description}
        profile = {
            "hours_per_week": 8 + i % 4 * 2,
            "weeks_available": 6 + i % 3 * 2,
            "team_size": 1 + i % 2,
            "skills": ["Python", "spreadsheets"],
            "goal": "portfolio",
        }
        evidence = [
            {
                "evidence_id": f"card_{0xA000 + i:04x}#c{j}",
                "quote": quote,
                "source": source,
                "url": urls[source],
                "synthetic": True,
            }
            for j, (quote, source) in enumerate(zip(quotes, sources, strict=True))
        ]
        for dimension, draft in zip(DIMS, drafts, strict=True):
            if draft is None:
                label = abstain(f"No supporting evidence for {dimension}.")
            else:
                score, cards, reason = draft
                label = {
                    "score": score,
                    "confidence": 0.7,
                    "evidence_ids": [evidence[j]["evidence_id"] for j in cards],
                    "reason": reason,
                }
            validate_prediction(label, {e["evidence_id"] for e in evidence}, dimension)
            messages = messages_for(idea, profile, evidence, dimension)
            messages.append({"role": "assistant", "content": json.dumps(label)})
            rows.append(
                {
                    "id": f"{idea_id}:{dimension}",
                    "idea_id": idea_id,
                    "domain": domain,
                    "dimension": dimension,
                    "idea": idea,
                    "profile": profile,
                    "evidence": evidence,
                    "label": label,
                    "hand_checked": False,
                    "messages": messages,
                }
            )
    return rows


if __name__ == "__main__":
    path = BASE.parents[1] / "eval/finetune_ood.jsonl"
    content = "".join(json.dumps(row) + "\n" for row in build())
    if not path.exists() or path.read_text() != content:
        path.write_text(content)
    print("OOD: 60 rows / 10 unseen domains")
