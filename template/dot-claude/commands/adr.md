---
description: Record a decision as an ADR in .ai/adr/ — options, decision, consequences, revisit trigger.
argument-hint: "<decision to record>"
---

Write an ADR when a choice is hard to reverse, affects more than one task, or will be questioned later: stack,
data model, hosting, auth, an external service, a pattern every feature will follow.

1. Next number: one more than the highest `.ai/adr/NNNN-*.md`. Copy `.ai/adr/0000-template.md` to
   `.ai/adr/NNNN-short-title.md` with `Status: Proposed`.
2. Fill in Context from facts you observed (cite `path:line` or the source), with at least two real options and
   what each costs. Use the researcher agent for anything you have not verified.
3. Show it to the human with a recommendation. When they accept, set `Status: Accepted` and record their words in
   the milestone's Decisions.
4. An Accepted ADR is immutable (the file guard enforces it). To change course, write a new ADR and set the old
   one's Status line to `Status: Superseded by NNNN`, the only edit allowed.

Decision: $ARGUMENTS
