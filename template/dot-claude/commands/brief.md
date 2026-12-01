---
description: Write or revise .ai/BRIEF.md with the human — problem, users, outcomes, non-goals, constraints, risks.
argument-hint: "[what the project is, in a sentence]"
---

Goal: a brief the human recognises as theirs, where every line is something they said or confirmed.

1. Read `.ai/BRIEF.md` and `.ai/STATE.md`. If the repository has code, skim its README and layout so your
   questions are specific.
2. Ask the human about each empty section, a few questions at a time, offering options where you can
   ("Who uses it first: A, B or C?"). Never fill a section with your own guess.
3. Turn their answers into short, testable lines. An outcome is observable ("an editor publishes a post in under a
   minute"), not a feeling ("easy to use").
4. Show the draft and apply their corrections. Then write `.ai/BRIEF.md` and set `.ai/STATE.md ## Now` to
   "Brief done; next /milestone <first outcome>".
5. Open questions the human could not answer go under "Risks and open questions", each with what would settle it.
6. Stage `.ai/BRIEF.md` and `.ai/STATE.md` by path and ask the human to approve the commit `docs: add brief`, so
   the first milestone starts from a committed brief.

Arguments: $ARGUMENTS
