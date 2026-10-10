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
| `type` | `single`, `multi`, `pbq_match`, `pbq_order` |
| `style` | `recall`, `scenario`, `comparison`, `best`, `first`, `negative`, `pbq` |
| `difficulty` | 1 (recognise), 2 (apply in a straightforward scenario), 3 (discriminate between close options in a realistic scenario) |
| `concept` | kebab-case tag naming the principle tested; questions sharing a tag are variants of one another |
| `stem` | markdown; may contain an exhibit (log extract, rule table) |
| `explanation` | full teaching explanation of why the right answer is right |
| `teaching_point` | one sentence stating the principle |
| `reinforcement_example` | a different concrete example of the same principle, in a different context |
| `refs` | optional list such as `["official:1.1", "guide:p4"]` |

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

At least 4 pairs (6 to 8 is better). Categories may be reused or unused.

### pbq_order (put steps in order)

`steps` lists the steps **in the correct order**; the app shuffles them. Each step has `text` and `rationale`. At least 4 steps.

## 5. Question quality rules

- At least 60% of each objective's questions must be scenario-based (`scenario`, `best`, `first`, `negative`, `pbq`). Use realistic organisations, roles, systems and incidents. Vary industries (retail, NHS-style healthcare trust, local council, bank, manufacturer, university, SaaS start-up, law firm, logistics).
- Difficulty mix per objective: roughly 25% level 1, 50% level 2, 25% level 3.
- Every wrong option must be plausible and grounded in a real misunderstanding. Give each a `misconception` naming that misunderstanding. No joke options, no "all/none of the above".
- One clearly best answer. If a distractor could be argued correct, rewrite the scenario so the clue that eliminates it is explicit.
- Negative wording: put NOT, LEAST or EXCEPT in capitals in the stem and use `"style": "negative"` sparingly (no more than about 10%).
- BEST, FIRST, NEXT, MOST wording: capitalise the keyword and make the ranking defensible from the scenario.
- Balance the correct-answer letter across each file (no letter more than about 35%). Do not let the longest option usually be correct.
- Write several variants per concept in different contexts (same `concept` tag) so the learner can be retested without repeating an item.
- Give every option a `concept` tag where it names a distinct concept; this powers confusion tracking.
- Keep stems self-contained, typically 30 to 90 words. Options are usually short phrases.
