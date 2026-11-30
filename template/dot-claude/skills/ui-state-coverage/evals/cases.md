# ui-state-coverage evals

## Should trigger
1. "Did I cover all the states on the new OrdersTable?"
2. "Check the loading, empty and error states of the settings page before I review T3."
3. T4 adds a modal that fetches data on open; the agent is about to run `/review T4`.

## Should not trigger
1. "Make the hero section feel more premium." (design direction: a design skill)
2. "Add an index on orders.created_at." (backend only)

## Expected output for case 1
A report with `Components checked: 1`. The OrdersTable section has kind async data view and rows for skeleton,
loaded, empty, error, partial and stale, each marked ✓/⚠/✗/n/a with `file:line` or a reason. Then a graded gap
list, for example "Critical · error: fetch failure shows nothing; add an inline error with Retry", and the global
checks line.
