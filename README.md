# Security+ SY0-701 study app

A free, offline study app for the CompTIA Security+ SY0-701 exam. It teaches each objective, tests you
one question at a time, explains every answer, and plans your revision around what you actually get wrong.

![The dashboard on day 24 of a 30-day course](docs/screenshots/dashboard.png)

You set an exam date and how long you can study each day. The app builds a day-by-day plan, takes a
short diagnostic to see where you are starting from, and then tells you what to do next each time you
open it: a review that is due, today's lesson, a quiz, or a mock exam.

- **49 lessons**, about 115,000 words, covering all 28 official objectives and 134 sub-objectives.
- **1,031 questions**, written for this app: 655 for practice and 376 kept back for mock exams, so every
  mock has questions you have not seen. Most are scenarios, and 75 are performance-based tasks
  (matching, ordering, firewall rules and log analysis).
- **Every answer is explained**, including why each wrong option is wrong and the misunderstanding
  behind it.
- **Spaced review**, so topics come back the next day, after 3 days, after a week and later, until
  they stick.
- **Timed mock exams**: 90 questions in 90 minutes, weighted like the real exam.
- **Runs on your own computer.** No account, no sign-up, no tracking. Your progress stays in one file.

## Lessons

Each lesson starts with what you should be able to do by the end, teaches the idea in plain English,
then builds to the detail the exam expects. Comparison tables separate the concepts people mix up. Each
one ends with how it tends to be tested, a knowledge check, a short test and a summary of your own
mistakes.

![A lesson on PKI and key escrow](docs/screenshots/lesson.png)

## Questions that explain themselves

Questions come one at a time and the answer stays hidden until you commit. You also say how sure you
were, which matters: a confident wrong answer usually means a misconception rather than a gap.

When you get one wrong, you see why your answer was wrong, why the right one is right, what every other
option was for, the misunderstanding behind your choice, and another example of the same principle.
Then you get a fresh question on the same idea, in a different setting.

![Feedback after a wrong answer](docs/screenshots/feedback.png)

Performance-based tasks ask you to match items to categories or put steps in order, such as incident
response or evidence collection. They are text exercises, not a copy of the real exam interface.

![A performance-based ordering task](docs/screenshots/pbq.png)

## A plan that keeps up with you

The 30-day plan front-loads the foundations, gives time to each domain in line with the official
weightings, and saves the last week for mock exams, weak areas and exam technique. Fall behind and it
rebalances: unfinished lessons move forward and nothing is quietly dropped. If your days are too full,
it says so rather than skipping work.

![The study plan](docs/screenshots/plan.png)

## Revision and mastery

Every sub-objective has a mastery level: Not started, Introduced, Developing, Practising, Proficient or
Exam ready. You only move up by answering well, across different days and harder questions. Reading a
lesson is not enough. A wrong answer on something you had mastered brings it back down and schedules a
review for the next day. If you keep confusing two concepts, the app notices and gives you a drill that
sets them side by side.

![Topics due for review](docs/screenshots/revision.png)

## Mock exams

Full mocks have 90 questions in 90 minutes, spread across the five domains in the official proportions,
with performance-based tasks first. Answers stay hidden until you submit. You can flag questions and
come back to them, and the timer submits for you at zero.

![A mock exam in progress](docs/screenshots/mock.png)

## Progress, honestly

The progress page shows accuracy by domain, by question type, by difficulty and by how sure you were.
The readiness estimate looks at coverage, recent accuracy, retention and timed mock results, and lists
the objectives that are still weak even when your overall scores look good.

A practice percentage is not a CompTIA scaled score, and no practice result guarantees a pass.

![The progress page](docs/screenshots/progress.png)

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/dashboard-phone.png" alt="The dashboard on a small screen"></td>
    <td width="50%"><img src="docs/screenshots/dashboard-dark.png" alt="The dashboard in dark mode"></td>
  </tr>
  <tr>
    <td>Works on small screens.</td>
    <td>Follows your system's light or dark setting.</td>
  </tr>
</table>

## Getting started

You need Python 3.11 or later.

On Windows, in PowerShell, from the folder you downloaded:

```powershell
pip install -r requirements.txt
python app.py --open
```

Or double-click `start.bat`.

On macOS or Linux:

```bash
pip install -r requirements.txt
python3 app.py --open
```

The app opens at http://127.0.0.1:8701/ and only your own computer can reach it. Stop it with Ctrl+C.
Your progress is kept between runs.

Then:

1. Enter your exam date and how many minutes a day you can study.
2. Take the diagnostic: 35 questions, untimed, with an "I don't know" option. It shows where you are
   starting from, not whether you are ready.
3. Press **Continue** each time you sit down to study.

### The first run downloads CompTIA's objectives

The official exam objectives belong to CompTIA, so they are not in this repository. The first time it
starts, the app downloads the objectives PDF directly from CompTIA and builds the official item lists
and acronym list on your computer. If you are offline at the time, the course still works and shows
the sub-objective headings instead; run this later to add the full lists:

```bash
python scripts/fetch_official.py
```

## Your progress and backups

Everything you do is saved straight away to `progress/progress.db`. A backup is taken every time the
app starts, and before any import or restore. From Settings you can back up, restore, and export your
progress as a file to move to another computer. If the progress file is ever damaged, the app moves it
aside, restores the newest good backup and tells you.

## Good to know

- SY0-701 is CompTIA's current Security+ exam. According to CompTIA, its successor (SY0-801) is expected
  on or around 17 November 2026, and SY0-701 in English retires on 11 June 2027. Check which version you
  have booked.
- The real exam has a maximum of 90 questions in 90 minutes and is scored from 100 to 900, with 750
  needed to pass ([CompTIA, 2026](https://www.comptia.org/en-us/certifications/security/v7/)).
- Every lesson and question here was written for this app from the public objectives. None is an
  official or real exam question.
- Lessons cite page numbers in the free
  [CompTIA Security+ SY0-701 Full Learning Guide](https://artempolynko.com/wp-content/uploads/2025/05/CompTIA-Security-Guide.pdf)
  by Artem Polynko, if you want to read along. The guide is not included here, and where it is out of
  date or wrong, the lessons say so and teach the current version.
- Spotted a mistake in a question or lesson? Please open an issue with the question number.

## Licence

The code is free software under the GNU General Public License version 3, with additional terms under
section 7: the "Built by Jatzo" credit must stay visible, changed versions must say they have been
changed, and the Jatzo name and logo are not licensed for other use. The lessons and questions are
licensed under CC BY-NC-SA 4.0. The details are in [NOTICE.md](NOTICE.md), [LICENSE](LICENSE) and
[LICENSE-CONTENT.txt](LICENSE-CONTENT.txt).

CompTIA and Security+ are registered trademarks of CompTIA, Inc. This project is not affiliated with,
sponsored by or endorsed by CompTIA.

## For maintainers

```bash
python -m pytest -q
python scripts/validate_content.py --coverage
python scripts/make_demo_db.py --db .uitest/demo.db
python scripts/take_screenshots.py --db .uitest/demo.db
```

The tests cover the learning logic, persistence, the rule that answers never reach the browser early,
and the content itself. The validator checks every lesson and question against the schema in
[docs/content-schema.md](docs/content-schema.md). The last two commands rebuild the screenshots above
from a demo learner, using headless Microsoft Edge.

---

<a href="https://jatzo.co.uk/?utm_source=security-plus-study&utm_medium=readme"><img src="static/brand/jatzo-48.png" width="20" height="20" alt=""> Built by Jatzo</a>
