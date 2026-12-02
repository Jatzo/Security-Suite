# Content authoring guide and schema

All lessons and questions are JSON files validated by `tutor/content.py`.
Run `python scripts/validate_content.py --objective <id> --coverage` after every change.
Invalid items are excluded from the app, so a failed validation means missing content.

## 1. Non-negotiable writing rules

1. **Never use the em dash character (U+2014)** or a spaced en dash as a dash. Use commas, colons, semicolons or full stops. The validator rejects them.
2. **British English** in all prose (organisation, behaviour, analyse, authorise, licence as a noun, centre, defence). Keep CompTIA's own spelling only when quoting an official objective item or acronym expansion (for example "Authorization models", "Organized crime").
3. **Original content only.** Never reproduce or imitate leaked exam items, never say a question "is from" or "will appear on" the exam, never describe generated questions as official CompTIA material.
4. **Technically accurate.** If unsure, choose the conservative, standards-based statement (NIST, IETF RFCs, vendor documentation). Do not invent statistics, products or standards.
5. **No authorship notes or tool credits, no branding, no fictional authors** in student-facing text.
6. **The supplied guide is unofficial.** It is not included in this repository. Cite its page numbers where it helps (the mapping is in `data/guide/sections.json`), and correct it where `sections.json` lists an accuracy note. The official objectives are the source of truth for scope and terminology: `data/objectives.json` holds the outline, and the official item lists are built locally from CompTIA's PDF by `python scripts/fetch_official.py`.

7. **Acronyms carry their expansion.** In question text, every acronym is followed straight away by its expansion in brackets, such as "RTO (recovery time objective)", taken from the official acronym list (`data/official/acronyms.json`, built on first run from CompTIA's PDF and not shipped with the repository) with British spelling, at its first use in each field (stem, each option, each rationale, explanation, teaching point, reinforcement example). If the expansion would echo the answer, reword the question. Older questions are not all converted yet.

## 2. Markdown subset (for any field documented as markdown)

The app renders a small, safe subset. Raw HTML is escaped and will show as text.

- Paragraphs separated by a blank line.
- Headings: `### Heading` and `#### Subheading` only (the lesson section heading is already shown, so do not repeat it).
- Bullet lists with `- ` and numbered lists with `1. `. One level only.
- Tables: GitHub pipe tables with a header separator row (`|---|---|`).
- `**bold**`, `*italic*`, `` `inline code` ``.
- Fenced code blocks with three backticks for logs, firewall rules, commands and config.
- Blockquotes with `> ` for callouts. Start with `**Exam tip:**`, `**Watch out:**` or `**Analogy:**`.

## 3. Lesson files: `data/lessons/L<objective>[letter].json`

One file per lesson. An objective may be split into several lessons (`L2.4a`, `L2.4b`) when it is large; each lesson should take 25 to 50 minutes including its questions. Every topic of the objective must be taught by at least one lesson.

```json
{
  "id": "L1.1",
  "objective_id": "1.1",
  "title": "Security controls: categories and types",
  "order": 1,
  "estimated_minutes": 40,
  "topics": ["1.1.categories", "1.1.types"],
  "learning_objectives": [
    "Classify any control into one of the four categories: technical, managerial, operational or physical.",
    "Identify a control's type from what it does in a scenario."
  ],
  "sections": [
    {
      "heading": "Why controls are described two ways",
      "topics": ["1.1.categories", "1.1.types"],
      "body": "Markdown. Start from the underlying idea, then build to exam-level detail. Use realistic workplace scenarios, comparison tables, and callouts."
    }
  ],
  "exam_relevance": "Markdown. How the concept tends to be tested, which scenario clues point to which answer, which pairs are easy to confuse. Never claim specific questions will appear.",
  "misconceptions": [
    {"misconception": "A security camera is always a detective control.", "correction": "A visible camera also deters; the type depends on the purpose described in the scenario."}
  ],
  "key_terms": [
    {"term": "Compensating control", "definition": "An alternative control used when the primary control is not feasible, providing comparable risk reduction."}
  ],
  "key_distinctions": [
    {"concepts": ["Preventive", "Deterrent"], "distinction": "Preventive physically or technically stops the action; deterrent only discourages it.", "tags": ["preventive-control", "deterrent-control"]}
  ],
  "summary": "Markdown, five to ten bullet points.",
  "explain_prompts": [
    {"prompt": "In your own words, explain why a firewall rule is a technical preventive control.", "model_answer": "It is enforced by technology (technical) and it stops unauthorised traffic before harm occurs (preventive)."}
  ],
  "guide_refs": [
    {"pages": [3, 4, 5], "section": "1.1 Security Control Types and Categories", "coverage": "partial", "note": "Omits the operational category."}
  ],
  "supplementary_sources": [
    {"title": "NIST SP 800-53 Rev. 5, Security and Privacy Controls", "url": "https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final", "used_for": "Control families and terminology"}
  ]
}
```

Requirements:

- `learning_objectives`: 2 to 6 "By the end you can..." statements.
- `sections`: usually 3 to 7. Each body should teach properly: plain-English concept first, then the technical detail Security+ expects, at least one realistic business scenario, and a comparison table wherever two or more concepts are easily confused. Aim for 1,500 to 3,500 words per lesson in total.
- Every official item listed under the lesson's topics in `data/objectives.json` must be explained somewhere in the lesson. Check the list item by item.
- `misconceptions`: 3 or more. `key_terms`: every official item plus important acronyms. `key_distinctions`: 2 or more, with kebab-case `tags` that match the `concept` tags used in questions where possible.
- `explain_prompts`: 2 or more own-words prompts with model answers (the learner self-assesses against the model answer).
- `guide_refs`: use the page numbers in `data/guide/sections.json`; use `"coverage": "none"` with `"pages": []` if the guide does not cover the lesson.
- `supplementary_sources`: real, stable, authoritative URLs only (nist.gov, csrc.nist.gov, rfc-editor.org, datatracker.ietf.org, owasp.org, cisa.gov, mitre.org, first.org, ico.org.uk, gdpr-info.eu or eur-lex.europa.eu, pcisecuritystandards.org, cloud vendor documentation). Do not invent URLs; if unsure of an exact deep link, use the organisation's well-known publication landing page.

## 4. Question files: `data/questions/<objective>.json`

```json
{"objective_id": "1.1", "questions": [ ... ]}
```

Common fields for every question:

| Field | Meaning |
|---|---|
| `id` | `"<objective>-NNN"` such as `1.1-001`, or `"<objective>-pbqNN"` for PBQs |
| `objective_id` | official objective id |
| `topics` | one or more topic ids from that objective |
| `type` | `single`, `multi`, `pbq_match` (optionally with a network `diagram`), `pbq_order`, `pbq_firewall`, `pbq_log` |
| `style` | `recall`, `scenario`, `comparison`, `best`, `first`, `negative`, `pbq` |
| `difficulty` | 1 (recognise), 2 (apply in a straightforward scenario), 3 (discriminate between close options in a realistic scenario) |
| `concept` | kebab-case tag naming the principle tested; questions sharing a tag are variants of one another |
| `stem` | markdown; may contain an exhibit (log extract, rule table) |
| `explanation` | full teaching explanation of why the right answer is right |
| `teaching_point` | one sentence stating the principle |
| `reinforcement_example` | a different concrete example of the same principle, in a different context |
| `refs` | optional list such as `["official:1.1", "guide:p4"]` |
| `mock_only` | optional `true`: held back for mocks and never used in practice, lessons, reviews, drills or the diagnostic, so mocks always have unseen questions. See section 6 for the reserve sizes |
| `retired` | optional `true`: never selected again, but kept so past sessions and attempts still load. A question cannot be both |

**Ids are permanent.** Never delete, renumber or reuse a question id: past sessions refer to it, and their review pages re-mark old answers against the current content. Keep an id only for edits to wording, stem or rationale that leave every option's meaning and correctness unchanged. Any other change (a different answer, an option with a new meaning, a new scenario) means marking the old question `"retired": true` and adding the new version under a new id. Old attempts are not rescored.

### single (one best answer, exactly four options)

```json
{
  "id": "1.1-004",
  "objective_id": "1.1",
  "topics": ["1.1.types"],
  "type": "single",
  "style": "best",
  "difficulty": 2,
  "concept": "compensating-control",
  "stem": "A hospital runs a legacy imaging system that cannot support disk encryption. The security team places the system in a locked room with badge access and isolates it on its own VLAN. Which control type BEST describes these measures?",
  "options": [
    {"key": "A", "text": "Corrective", "correct": false, "rationale": "Corrective controls restore systems after an incident; nothing here responds to an incident.", "misconception": "Treats any change made after finding a weakness as corrective.", "concept": "corrective-control"},
    {"key": "B", "text": "Compensating", "correct": true, "rationale": "The primary control (encryption) is not feasible, so alternative controls provide comparable protection.", "concept": "compensating-control"},
    {"key": "C", "text": "Directive", "correct": false, "rationale": "Directive controls instruct people what to do, such as policies or signage.", "misconception": "Confuses enforced physical and network restrictions with instructions.", "concept": "directive-control"},
    {"key": "D", "text": "Deterrent", "correct": false, "rationale": "A locked room does discourage, but the scenario's key point is substitution for an infeasible control.", "misconception": "Picks a secondary effect instead of the purpose stated in the scenario.", "concept": "deterrent-control"}
  ],
  "explanation": "When the scenario says a required control cannot be used and something else is put in its place, the answer is compensating...",
  "teaching_point": "A compensating control substitutes for a primary control that cannot be implemented.",
  "reinforcement_example": "A payment terminal vendor cannot patch an old operating system, so the merchant adds strict network segmentation and enhanced monitoring as compensating controls."
}
```

### multi (choose N, five or six options)

Same as single, plus `"select": 2`. The stem must say how many to choose, for example `"... (Select TWO.)"`. Exactly `select` options have `"correct": true`.

### pbq_match (drag-and-drop style matching, shown as dropdowns)

```json
{
  "id": "1.1-pbq01",
  "objective_id": "1.1",
  "topics": ["1.1.types"],
  "type": "pbq_match",
  "style": "pbq",
  "difficulty": 2,
  "concept": "control-type-classification",
  "stem": "A retail company has listed the controls below. Assign each control its PRIMARY control type.",
  "categories": ["Preventive", "Detective", "Corrective", "Deterrent", "Compensating", "Directive"],
  "pairs": [
    {"item": "Restoring a database from last night's backup after ransomware", "answer": "Corrective", "rationale": "Restores normal operation after an incident."}
  ],
  "explanation": "...",
  "teaching_point": "...",
  "reinforcement_example": "..."
}
```

At least 4 pairs (6 to 8 is better). Categories may be reused or unused. Item texts must be distinct.

Optional fields on `pbq_match`:

- `accept` on a pair: other categories that are also right for that item (for example an IDS sensor that could sit in two places). Use it rather than writing an item with one arguable answer.
- `concepts`: `{"category text": "concept-tag"}`. When the learner picks the wrong category, the app records a confusion pair from these tags, which can later trigger a contrast drill. Without it the category text is turned into a tag, and the pair is only recorded if a single or multi question already uses that tag.

#### Network diagram (drag and drop)

Add a `diagram` to a `pbq_match` item and the controls are dragged onto a drawn network instead of chosen from a list (the list stays underneath for keyboard and screen-reader use, and both stay in step).

```json
"categories": ["Internet edge", "Screened subnet", "Internal LAN", "Not needed"],
"diagram": {
  "zones": [
    {"name": "Internet", "row": 1, "col": 1, "drop": false},
    {"name": "Internet edge", "row": 1, "col": 2},
    {"name": "Screened subnet", "row": 1, "col": 3},
    {"name": "Internal LAN", "row": 2, "col": 2}
  ],
  "links": [["Internet", "Internet edge"], ["Internet edge", "Screened subnet"], ["Internet edge", "Internal LAN"]]
}
```

- Zones sit on a grid (`row` and `col` 1 to 6, one zone per cell). `"drop": false` marks scenery such as the Internet cloud.
- Every drop zone must also be a category. A category that is not a zone (such as "Not needed") is shown as a bin below the diagram, for distractor controls.
- `links` draws a line between two zones. Both zones must be in neighbouring cells (diagonals count). Lines run from centre to centre underneath the zones, so a line that skipped a cell could pass hidden under a third zone, and the validator rejects it. Lay the network out so that linked zones touch, as in the example: the edge firewall in the middle, the screened subnet to one side and the LAN below.

### pbq_order (put steps in order)

`steps` lists the steps **in the correct order**; the app shuffles them. Each step has `text` and `rationale`. At least 4 steps.

### pbq_firewall (write firewall rules)

The learner fills in a rule table from dropdowns. The app tests the rules against traffic cases, first match wins, with an implicit deny after the last rule. Any ruleset that handles every case correctly is accepted, so there is no single exact answer.

```json
{
  "type": "pbq_firewall",
  "stem": "Customers must reach the shop over HTTPS. Only the admin workstation may manage the web server over SSH. Write the rules.",
  "networks": [
    {"name": "Web server", "cidr": "172.16.10.10/32"},
    {"name": "Internal LAN", "cidr": "10.0.0.0/16"},
    {"name": "Admin workstation", "cidr": "10.0.5.20/32"}
  ],
  "protocols": ["TCP", "UDP", "ICMP"],
  "ports": ["22", "443", "3389"],
  "rule_count": 3,
  "tests": [
    {"description": "A customer opens the shop", "source": "203.0.113.7", "destination": "172.16.10.10",
     "protocol": "TCP", "port": 443, "expect": "Allow", "rationale": "Public HTTPS is the shop's purpose."},
    {"description": "A customer pings the web server", "source": "203.0.113.7", "destination": "172.16.10.10",
     "protocol": "ICMP", "port": null, "expect": "Deny", "rationale": "Nothing in the requirements needs ICMP."}
  ],
  "model_rules": [
    {"source": "Any", "destination": "Web server", "protocol": "TCP", "port": "443", "action": "Allow"},
    {"source": "Admin workstation", "destination": "Web server", "protocol": "TCP", "port": "22", "action": "Allow"}
  ]
}
```

- Dropdown values: network names plus `Any` for source and destination; `protocols` plus `Any` (from TCP, UDP, ICMP, ESP); `ports` plus `Any`; action `Allow` or `Deny`. The app sorts every list, so authored order gives nothing away.
- Tests are new connections; return traffic is assumed to be handled statefully. ICMP and ESP tests have `"port": null`, and only a rule with port `Any` matches them.
- Use documentation and private ranges only: RFC 1918 (10/8, 172.16/12, 192.168/16) and RFC 5737 (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24).
- At least 4 tests, with at least one Allow and one Deny. `rule_count` is 2 to 8 and at least the number of `model_rules`.
- Scoring is the mean of the pass rate on Allow tests and the pass rate on Deny tests, so an empty ruleset or one allow-everything rule scores 50%. Fully correct only if every test passes.
- The validator runs `model_rules` against every test, and checks least privilege: widening any specific cell of an Allow rule to `Any` must make at least one test fail. If it does not, add a Deny test that needs that restriction (for example the same port from a different source).

### pbq_log (read a log, identify the attack)

The learner clicks the lines that show the attack and answers one to four dropdown questions about it.

```json
{
  "type": "pbq_log",
  "stem": "The VPN gateway raised an alert overnight. Review the log extract.",
  "log_source": "VPN gateway authentication log",
  "log": ["02:14:01 auth fail user=a.khan src=198.51.100.23", "..."],
  "flag_lines": [0, 1, 2],
  "optional_lines": [3],
  "fields": [
    {"prompt": "Which attack is shown?",
     "options": ["Password spraying", "Brute force", "Credential replay", "Account lockout"],
     "answer": "Password spraying",
     "rationale": "One password is tried once against many accounts from one source.",
     "misconceptions": {"Brute force": "Brute force tries many passwords against one account.", "...": "..."},
     "concepts": {"Password spraying": "password-spraying", "Brute force": "brute-force"}}
  ]
}
```

- `log`: 4 to 40 lines, shown numbered and exactly as written (never rendered as Markdown). Make lines realistic for the stated source.
- `flag_lines`: 0-based indices of the lines that show the attack. `optional_lines`: arguable lines that are not scored either way. Some lines must be benign.
- `fields`: 3 to 6 options each, one `answer`, a `rationale`, and a `misconceptions` entry for every wrong option. The no-"all/none of the above" and no-letter-reference rules apply. `concepts` is optional and works as in `pbq_match`.
- Scoring: line overlap (lines both expected and flagged, divided by lines either expected or flagged) counts as one part, and each field counts as one part. Fully correct only if the flagged lines match exactly and every field is right.

### Exhibits

Any PBQ may carry an `exhibit` (Markdown, such as a short network description or policy extract) shown above the task.

### The challenge set: `data/challenge/challenge.json`

`{"questions": [...]}` in the same schema as section 4, single and multi only, with ids such as `5.2-901` (the number is 901 or above, so it cannot clash with the normal files). The loader validates them like any question and reports problems with the prefix `challenge/challenge.json`. They are kept out of every pool: no mock, practice, review, drill or score uses them, and they cannot be `mock_only` or `retired`. They are shown on the Challenge set page, which marks answers statelessly. Write them harder than the normal bank: two defensible options with one stated constraint deciding, stems of 40 to 90 words, and risk, continuity and governance topics.

## 5. Question quality rules

- At least 60% of each objective's questions must be scenario-based (`scenario`, `best`, `first`, `negative`, `pbq`). Use realistic organisations, roles, systems and incidents. Vary industries (retail, NHS-style healthcare trust, local council, bank, manufacturer, university, SaaS start-up, law firm, logistics).
- Difficulty mix per objective: roughly 15% level 1, 45% level 2, 40% level 3 (see section 6).
- Every wrong option must be plausible and grounded in a real misunderstanding. Give each a `misconception` naming that misunderstanding. No joke options, no "all/none of the above".
- One clearly best answer. If a distractor could be argued correct, rewrite the scenario so the clue that eliminates it is explicit. At difficulty 3, exactly one option is best under the stated constraint, and the runner-up's rationale names the constraint that rules it out.
- Negative wording: put NOT, LEAST or EXCEPT in capitals in the stem and use `"style": "negative"` sparingly (no more than about 10%).
- BEST, FIRST, NEXT, MOST wording: capitalise the keyword and make the ranking defensible from the scenario.
- Balance the correct-answer letter across each file (no letter more than about 35%). Do not let the longest option usually be correct.
- Write several variants per concept in different contexts (same `concept` tag) so the learner can be retested without repeating an item.
- Give every option a `concept` tag where it names a distinct concept; this powers confusion tracking.
- Keep stems self-contained. Length mix and option form are set in section 6.

## 6. Exam realism standard

The aim is a bank the learner cannot pass by memory: every question as close to how CompTIA writes them as possible, and harder rather than easier. Real exam questions are confidential, so the standard is calibrated against what CompTIA publishes: the exam objectives and its free sample questions (https://www.comptia.org/en-us/certifications/security/v7/practice-questions/). Use the samples for style only; never copy or paraphrase them.

What the samples show: stems of about 14 to 50 words (median about 24), four options of mostly one or two words, about four in ten short recall questions, the rest brief scenarios. Realism comes from wrong options close enough that only exact knowledge separates them, and from giving no clues.

- **Length mix** (single and multi): about 40% short (up to 30 words), 45% medium (31 to 60), 15% long (over 60, usually with an exhibit such as a log extract, rule table or policy text). Term options of one or two words are normal; make all four the same form.
- **Difficulty**: 15% level 1, 45% level 2, 40% level 3. Level 3 means the runner-up would be right in a slightly different scenario.
- **Multi-select**: about 10% of single and multi questions.
- **No clue echo.** No distinctive stem word may appear in the correct option unless a wrong option also has it. Watch for acronym echoes too (MFA in the stem, "multifactor" in the answer). The validator flags word echoes as warnings; acronym echoes need reading.
- **Real wrong options.** Every wrong option is a real control, attack, protocol or term that would be the answer in another scenario.
- **Parallel options.** Similar length and grammar. The correct option is never the only long or only qualified one.
- **Variants.** At least 3 questions per `concept`, in different industries, testing the principle from different directions: identify it from a description, choose it for a need, reject it as wrong for a situation, or place it in a sequence.
- **PBQs.** At least 2 per objective, of more than one type where the objective allows: firewall rules, log analysis, network placement, ordering, matching.
- **Mock-only reserve.** Enough for 4 full mocks with no repeated question: 44 / 80 / 64 / 100 / 72 single and multi questions for Domains 1 to 5, and 16 PBQs. About a quarter of each new batch is marked `mock_only`, and no topic may be left with fewer than 4 practice questions. Once the reserve targets above are met, a batch written to enlarge a small practice pool may be entirely practice.
- **Term-discrimination items.** Include short items on the objective's own terms (for example risk appetite, tolerance and threshold; controller, processor and custodian) where the wrong options are sibling terms. Keep the stem to a definition or a one-line scenario, describe the technology without naming it where that suits, and make the stem word the clue only when the definition itself is the knowledge being tested.
- **Accuracy.** Each new batch is answered blind by a second reviewer without the key before it is accepted. Any disagreement with the key is resolved against standards sources (NIST, IETF RFCs, vendor documentation), not by majority.

Run `python scripts/validate_content.py --objective <id>` to see the realism warnings for one objective item by item, or `--realism` for the whole bank. They are warnings. Read each one and decide.
