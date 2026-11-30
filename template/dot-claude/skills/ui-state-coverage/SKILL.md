---
name: ui-state-coverage
description: Check a UI component or screen for every interaction state (default, hover, focus, loading, empty, error, disabled, success, offline) and for dead ends where an error or empty state offers no next action. Use when asked "did I cover all the states", "check the loading/empty/error states", when a task changes interactive UI, or before ticking or reviewing a UI task.
---

# UI state coverage

Verification, not redesign: name the missing state, its consequence and the fix shape, then stop. The state lists
and the report format are in [states.md](states.md).

## When
- A task adds or changes an interactive component, a data view, a form, a page or an overlay (modal, drawer,
  popover, dropdown).
- Before `/review` of a UI task, and when the human asks whether the states are covered.

## How
1. **Scope.** List the components to check from `git diff --name-only <base>` (or the human's request). If a named
   component cannot be found, ask; never guess. Check: every component has a file path.
2. **Kind.** Give each component a kind: interactive element, form field, async data view, page, or compound. A
   component that spans kinds is checked once per kind. Check: every component has at least one kind.
3. **Expected states.** Take the state list for each kind from [states.md](states.md). Every state gets a deliberate
   answer: covered, partial, missing, or `n/a` with a one-line reason. Check: no state is left blank.
4. **Read the code for each state.** Find where the component renders it (the branch, class, attribute or
   component). Apply the per-state checks in [states.md](states.md): a skeleton that matches the loaded size, an
   empty or error state with a next action, disabled shown by more than colour, focus distinct from hover, inline
   field errors. Check: every covered or partial mark cites `file:line`.
5. **Global checks.** No dead ends; state never shown by colour alone; touch targets at least 44×44 px on touch UIs;
   no layout shift between loading, empty and loaded; motion respects `prefers-reduced-motion`.
6. **Report.** Use the exact shape in [states.md](states.md). Grade each gap Critical (a dead end or a missing core
   state), Major (poor recovery, colour-only signalling, layout shift) or Minor. Critical and Major gaps go into
   the task's fix round before it is ticked.
7. **Runtime proof.** This skill reads code. When the project has a browser tool, confirm the Critical states on
   the running page and attach the screenshots to the task's evidence; otherwise write "not run in a browser".

## Not for
- Visual hierarchy, typography, colour or brand: use a design skill (`impeccable`, `emil-design-eng`,
  `taste-skill`).
- A full accessibility audit: this covers only state-level focus, colour and target-size checks.
- Backend-only changes, comment edits, or refactors that change no interactive behaviour.
