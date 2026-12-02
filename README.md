# Security+ SY0-701 study app

A free, offline learning tool for the Security+ SY0-701 exam. It teaches each objective, tests you one
question at a time, explains every answer, and plans your revision around what you actually get wrong.

I built it for myself, used it while I prepared, and it helped me pass. That is one person's experience,
not a promise. It is a study aid that works best next to other things, and it will not pass the exam for
you.

![The dashboard on day 24 of a 30-day course](docs/screenshots/dashboard.png)

The screenshots in this README show an earlier version of the app, from before the Weak areas, Unseen
questions, Challenge set, Exam day sheet and Acronyms pages were added. The pages they show still work
the same way.

## What this is, and what it is not

- **It is a learning tool.** Lessons, questions with full explanations, spaced review and a day-by-day
  plan, in one place, on your own computer.
- **It has nothing to do with CompTIA.** It is not made, checked or endorsed by them. CompTIA and
  Security+ are their trademarks. The only connection is that the app downloads their published
  objectives on first run so you can see them.
- **The questions are not exam questions.** I wrote them from the public objectives. They are not tuned
  to the real exam, and a good score here does not predict a good score there.
- **Use it with other things.** Read the official objectives yourself. Use a book or a video course
  beside it. Practise hands-on: set up a lab, read real logs, write a firewall rule. Try question sets
  from other sources, because every writer has blind spots. Check CompTIA's own page for the current
  exam details before you book.

I would treat it as one part of a plan, not the whole plan.

You set an exam date and how long you can study each day. The app builds a day-by-day plan, takes a
short diagnostic to see where you are starting from, and then tells you what to do next each time you
open it: a review that is due, today's lesson, a quiz, a mock exam or a drill on two ideas you keep
confusing.

## In short

- **49 lessons**, about 115,000 words of teaching, covering all 28 official objectives and 134
  sub-objectives.
- **2,195 questions** I wrote for this app: 1,366 for practice and 829 kept back for mock exams, enough
  for about nine full mocks with no question repeated. Most are scenarios.
- **107 performance-based tasks**: matching, ordering, placing controls on a network diagram, writing
  firewall rules (checked against test traffic) and reading logs to find an attack.
- **40 harder challenge questions**, kept apart from everything else.
- **Every answer is explained**, including why each wrong option is wrong and the misunderstanding
  behind it.
- **Spaced review**, so topics come back the next day, after 3 days, after a week and later.
- **Timed mock exams**: 90 questions in 90 minutes, weighted by the official domain percentages.
- **Runs on your own computer.** No account, no sign-up, no tracking. Your progress stays in one file.

## Lessons

Each lesson starts with what you should be able to do by the end, teaches the idea in plain English,
then builds to the detail the exam expects. Comparison tables separate the concepts people mix up. Each
one ends with how it tends to be tested, a knowledge check, a short test and a summary of your own
mistakes.

![A lesson on PKI and key escrow](docs/screenshots/lesson.png)

## Questions that explain themselves

Questions come one at a time and the answer stays hidden until you commit. You also say how sure you
were, which matters: a confident wrong answer usually means a misconception rather than a gap. A
question shows no objective, topic or difficulty until you have answered, because the real exam gives
no such hints.

When you get one wrong, you see why your answer was wrong, why the right one is right, what every other
option was for, the misunderstanding behind your choice, and another example of the same principle.
Then you get a fresh question on the same idea, in a different setting. If an answer looks wrong to
you, **Challenge it** under the feedback records it so the question can be checked.

![Feedback after a wrong answer](docs/screenshots/feedback.png)

Performance-based tasks are simulations of the kind of work the exam asks for. They are not a copy of
the real exam interface.

![A performance-based ordering task](docs/screenshots/pbq.png)

## Practice

- **Topic quizzes** for any objective, with a choice of difficulty.
- **Quick recall**: short, term-style questions (a stem of 35 words or fewer, every option four words or
  fewer). Practice questions only.
- **Weak areas** ranks all 28 objectives by your accuracy on questions you answered for the first time,
  weakest first. Each card shows the weak sub-topics, the pairs of ideas you mix up with a contrast
  drill, a 10-question practice button and the lesson links. An objective needs 3 first answers before
  it is called weak or fine, and the 75% line it uses is a rule of thumb, not a pass mark.
- **Unseen questions** counts the practice questions you have never answered, per objective, and starts
  a session drawn only from them.
- **Five short slideshows** on the topics that trip people up most: a worked firewall task, certificates
  and PKI, SAML, OAuth and OpenID Connect, Zero Trust, and risk management. Single-file copies are in
  `docs/` for opening on their own.
- **Challenge set**: 40 harder questions with two close options and one stated fact deciding between
  them, leaning on risk, continuity and governance. They never appear in a mock, practice session or
  drill, and never change your mastery or readiness. Your place in the set is kept in the browser only.

## A plan that keeps up with you

The 30-day plan front-loads the foundations, gives time to each domain in line with the official
weightings, and saves the last week for mock exams, weak areas and exam technique. Fall behind and it
rebalances: unfinished lessons move forward and nothing is quietly dropped. If your days are too full,
it says so rather than skipping work.

If you want to plan the last few days by hand, you can put that plan in `data/final_days.json` (the
format is in `tests/test_final_days.py`). The app lays it over the generated plan for the dates it
names. The file is personal, so git ignores it.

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
with performance-based tasks first, mixed by type rather than four matching tasks. Questions you have
not seen come first. There is also a full mock built only from questions you have never answered; if
there are not enough left, it says how many it found rather than adding repeats. Answers stay hidden
until you submit. You can flag questions and come back to them, and the timer submits for you at zero.

![A mock exam in progress](docs/screenshots/mock.png)

## Exam day sheet and acronyms

- **Exam day sheet**: a plan for the morning of the exam, a table of common mix-ups and how to tell
  them apart, quick facts (cryptography, PKI, recovery sites, backups, risk sums, ports) and exam
  technique. A printable copy is in `docs/exam-day-cheat-sheet.html`.
- **Acronyms**: the official SY0-701 acronym list in study order, those met most often in the question
  bank first, with a tick box per row saved in your browser.
- **Acronym quiz**: ten acronyms at a time, four possible meanings each. It works through the whole list
  once before any acronym comes round again. It never changes your mastery or readiness.

The acronym pages need the official list, which the app builds on first run (see below).

## Progress, honestly

The progress page shows accuracy by domain, by question type, by difficulty and by how sure you were.
A question you have answered before scores about 20 points higher than a new one, because you remember
it, so results pages show your score on questions new to you beside the overall score, and the Progress
page has a First try column beside each mastery level. The readiness estimate uses first attempts
wherever there are at least 30 of them, and lists the objectives that are still weak even when your
overall scores look good.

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
and acronym list on your computer, in `data/official/`. If you are offline at the time, the course still
works: lessons show the sub-objective headings instead of the full item lists, and the Acronyms page
says the list has not been downloaded. Run this later to add them:

```bash
python scripts/fetch_official.py
```

## Your progress and backups

Everything you do is saved straight away to `progress/progress.db`. A backup is taken every time the
app starts, and before any import or restore. From Settings you can back up, restore, and export your
progress as a file to move to another computer. If the progress file is ever damaged, the app moves it
aside, restores the newest good backup and tells you.

## What I would not trust

- Every lesson and question here was written for this app from the public objectives. None is an
  official or real exam question, and I make no claim that they match the real exam's wording,
  difficulty or mix of topics.
- Practice and mock percentages are not CompTIA scaled scores. The real exam is scored from 100 to 900,
  with 750 to pass, and you cannot convert one into the other. The readiness estimate uses rules of
  thumb, and it says so.
- Nothing here promises a pass. It helped me, but one person passing is not evidence that it will work
  for you.
- The worked numbers and clue words in the slideshows (other than the firewall one, which is checked
  against the same logic that marks the firewall tasks) have not been reviewed by an independent expert.
- The validator still reports realism warnings: many concepts have fewer than 3 question variants, two
  objectives have only one performance-based task, and 60% of the performance-based tasks are matching
  tasks, above the 50% I aim for. They are listed in `docs/coverage-report.md`.
- Older questions do not all expand every acronym yet.
- The study guide the lessons cite and the official objectives PDF are not included.

## Good to know

- SY0-701 in English retires on 11 June 2027. According to CompTIA, its successor, SY0-801, has
  launched and is now the version it recommends. Check which version you have booked.
- The real exam has a maximum of 90 questions in 90 minutes
  ([CompTIA](https://www.comptia.org/en-us/certifications/security/v7/)). Check CompTIA's current
  candidate page for anything that has changed.
- Lessons cite page numbers in the free
  [CompTIA Security+ SY0-701 Full Learning Guide](https://artempolynko.com/wp-content/uploads/2025/05/CompTIA-Security-Guide.pdf)
  by Artem Polynko, if you want to read along. The guide is not included here, and where it is out of
  date or wrong, the lessons say so and teach the current version.
- Spotted a mistake in a question or lesson? Please open an issue with the question number.

## Licence

The code is free software under the GNU General Public License version 3, with additional terms under
section 7: the "Built by Jatzo" credit must stay visible, changed versions must say they have been
changed, and the Jatzo name and logo are not licensed for other use. The lessons, questions, challenge
set, exam day sheet and slideshow text are licensed under CC BY-NC-SA 4.0. The details are in
[NOTICE.md](NOTICE.md), [LICENSE](LICENSE) and [LICENSE-CONTENT.txt](LICENSE-CONTENT.txt).

CompTIA and Security+ are registered trademarks of CompTIA, Inc. This project is not affiliated with,
sponsored by or endorsed by CompTIA.

## For maintainers

```bash
python -m pytest -q
python scripts/validate_content.py --coverage
python scripts/validate_content.py --write-report
python scripts/build_walkthroughs.py
python scripts/make_demo_db.py --db .uitest/demo.db
python scripts/take_screenshots.py --db .uitest/demo.db
```

The tests cover the learning logic, persistence, the rule that answers never reach the browser early,
and the content itself. One test runs the acronym quiz logic under Node and is skipped if Node is not
installed. The validator checks every lesson and question against the schema in
[docs/content-schema.md](docs/content-schema.md), and `--write-report` rebuilds
`docs/coverage-report.md`. `build_walkthroughs.py` rebuilds the single-file slideshow copies in `docs/`
after a change to `static/walkthrough/`. The last two commands rebuild the screenshots from a demo
learner, using headless Microsoft Edge.

---

<a href="https://jatzo.co.uk/?utm_source=security-plus-study&utm_medium=readme"><img src="static/brand/jatzo-48.png" width="20" height="20" alt=""> Built by Jatzo</a>
