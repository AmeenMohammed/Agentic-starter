---
description: Write or revise .ai/BRIEF.md with the human — problem, users, outcomes, non-goals, constraints, risks.
argument-hint: "[what the project is, in a sentence]"
---

Goal: a brief the human recognises as theirs, where every line is something they said or confirmed.

1. Read `.ai/BRIEF.md` and `.ai/STATE.md`. If the repository has code, skim its README and layout so your
   questions are specific.
2. Ask in three layers, not section by section. One open answer often fills several sections, so after each
   answer note what it settled and ask only about what is still missing, one or two questions per round:
   - **Problem**: what goes wrong, for whom and why that group first, and when. Ask for a concrete example and
     how people cope today.
   - **What to build**: the job the user is trying to get done (it goes under Problem), what is in this version
     and what is out (the non-goals), and the fixed limits (constraints).
   - **Success**: what the human would see that proves it worked, for the users and for whoever pays for it.
   If the human gives a lot at once, summarise what you took from it and ask only about the gaps. When they are
   unsure, offer options ("Who uses it first: A, B or C?"). Never fill a section with your own guess.
3. Turn their answers into short, testable lines. An outcome is observable ("an editor publishes a post in under a
   minute"), not a feeling ("easy to use").
4. Before drafting, grade each section and show the grades:

   | Section | Sufficient | Thin | Missing |
   |---|---|---|---|
   | Problem | A specific failure with an example, and when it happens | A direction, but abstract ("it's slow") | Nothing stated |
   | Users | Who, and why this group first | Who, but not why them | No user named |
   | Outcomes | Each one observable, for users and for the owner | A direction without a check ("more sales") | None |
   | Non-goals | At least one thing this version will not do | "Keep it small", nothing named | Not discussed |
   | Constraints | Stack, hosting, deadline and budget, or "none" said by the human | Some stated, others not asked | Not discussed |

   Missing: ask again before drafting. Thin: name the section and let the human choose to add more or keep it
   thin; a kept gap goes under "Risks and open questions". The human may skip a section; record the skip there.
5. Show the draft and apply their corrections. Then write `.ai/BRIEF.md` and set `.ai/STATE.md ## Now` to
   "Brief done; next /milestone <first outcome>".
6. Open questions the human could not answer go under "Risks and open questions", each with what would settle it.
7. Stage `.ai/BRIEF.md` and `.ai/STATE.md` by path, show the output of `python3 -I .claude/hooks/wf.py changed-files`
   as printed, and ask the human to approve the commit `docs: add brief`, so the first milestone starts from a
   committed brief.

Arguments: $ARGUMENTS
