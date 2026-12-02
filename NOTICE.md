# Licences and notices

Copyright (C) 2026 Jatzo.

This is free software and free course material. You can use it, share it and change it under the
licences below. It comes with no warranty, and it is not a guarantee of passing any exam.

## What is licensed how

| Material | Licence |
|---|---|
| Code: `app.py`, `tutor/`, `scripts/`, `tests/`, `static/` (except `static/brand/`), `start.bat`, `requirements.txt`, `pytest.ini` | GNU General Public License version 3 only, with the additional terms below. Full text: `LICENSE` |
| Course content: `data/lessons/`, `data/questions/`, `data/challenge/`, `data/glossary.json`, `data/exam_technique.md`, `data/exam_day_sheet.md`, `data/guide/sections.json`, the wording of the slides in `static/walkthrough/`, and `docs/` (including the built slideshows `docs/*-walkthrough.html` and the exam day cheat sheet `docs/exam-day-cheat-sheet.html`) | Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0). Full text: `LICENSE-CONTENT.txt` |
| The Jatzo name and logo: `static/brand/` | Not licensed, except to display the credit described below |
| Objective numbers and headings in `data/objectives.json` | Published by CompTIA. Included for reference only; not licensed by us |

The slideshows in `static/walkthrough/` mix both: their scripts, styles and page structure are code under the
GPL, and the words on the slides are course content under CC BY-NC-SA 4.0.

## Additional terms under section 7 of the GPL

The copyright holder adds these terms to the whole program, as section 7 of the GNU GPL version 3 allows.

1. **Attribution (section 7(b)).** Every copy and every modified version that has a user interface must
   keep displaying the notice "Built by Jatzo", with the Jatzo logo and a working link to
   https://jatzo.co.uk, where a user will reasonably see it during normal use. In this version it sits at
   the bottom of the sidebar on wide screens and in the top bar on small ones. You may move or restyle it
   within those limits and add your own credits beside it. You may not remove, hide or obscure it. The
   notice is part of the program's Appropriate Legal Notices.
2. **Modified versions (section 7(c)).** Do not present a modified version as the original. Say clearly,
   in its documentation and on its Sources page, that it has been changed and by whom.
3. **Trademarks (section 7(e)).** This licence grants no right to use the Jatzo name or logo, except to
   display the notice in term 1. Do not use them to name, brand or promote a modified version, or in a way
   that suggests Jatzo endorses it.

## Using the Jatzo logo

You may copy the files in `static/brand/` only as part of this program or a modified version of it, and
only to display the notice in term 1. You may resize them. You may not alter them or use them anywhere
else.

## Using the course content

The CC BY-NC-SA 4.0 licence requires attribution. Credit "Jatzo" with a link to https://jatzo.co.uk,
link to the licence and say if you changed anything. You may not use the content commercially, and if
you share an adapted version it must use the same licence.

## Third parties

- **CompTIA.** CompTIA and Security+ are registered trademarks of CompTIA, Inc. This project is not
  affiliated with, sponsored by or endorsed by CompTIA. The official exam objectives PDF is not part of
  this repository: the app downloads it from CompTIA on first run, and builds the official item lists and
  acronym list from it on your own computer, in `data/official/`, which is not part of this repository.
- **Practice questions.** Every lesson, question and challenge question was written for this course
  from the publicly available objectives. None is an official or real exam question.
- **Supplied study guide.** The free CompTIA Security+ SY0-701 Full Learning Guide by Artem Polynko is
  cited by page number. It is not included here; get it from its author.
- **Supplementary sources** cited in lessons (NIST, IETF, OWASP, MITRE, CISA, ICO and others) belong to
  their publishers and are linked, not copied.
- **Dependencies.** Flask is licensed under the BSD 3-Clause licence. PyMuPDF is licensed under the GNU
  Affero GPL version 3; section 13 of the GNU GPL version 3 allows it to be combined with this program.
  If you modify the program and let other people use it over a network, check what the Affero GPL
  requires of you. pytest, used only for the tests, is licensed under the MIT licence.

## No warranty

The program is provided without warranty, as set out in sections 15 and 16 of the GNU GPL. The course
content is provided as is, as set out in section 5 of CC BY-NC-SA 4.0. Practice scores are not CompTIA
scaled scores, and nothing here promises a pass.
