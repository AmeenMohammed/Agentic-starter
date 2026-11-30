# State sets, checks and report format

## Expected states by kind
Not every component needs every state, but each one needs a deliberate answer (covered, partial, missing, `n/a`
with a reason).

| Kind | States |
|---|---|
| Interactive element (button, link, toggle, chip) | default · hover (not on touch-only) · focus, visible and distinct from hover · active/pressed · loading (action in flight) · disabled, with the reason communicated · success/error feedback |
| Form field (input, select, textarea, checkbox, slider) | default · focus · filled · invalid, with an inline field-level message · disabled/read-only · submitting |
| Async data view (list, grid, table, tile) | skeleton/loading at the loaded layout's size · loaded · empty, saying why and offering an action · error, with recovery (retry, reload, other path) · partial (some items failed) · stale/revalidating |
| Page or screen | loading · loaded · empty · error with recovery · partial data · not authorised, with how to get access · offline (when the feature needs the network) |
| Compound (modal, drawer, popover, tooltip, dropdown) | closed · opening/closing transitions (or explicitly instant) · open · content loading · content loaded · content error with recovery · dismissal by outside click, Esc and the close control, all consistent |

## Per-state checks
- **Loading/skeleton:** the placeholder takes the loaded layout's space, or the page shifts when data arrives.
- **Empty:** says why it is empty (no data yet, filtered out, no permission) and offers the primary action. "No
  items" with no action is a dead end.
- **Error:** offers a next step. An error with no next step is a dead end.
- **Disabled:** shown by more than colour (icon, text, treatment).
- **Focus:** the ring is visible and differs from hover.
- **Success:** either clears itself or can be dismissed.
- **Invalid:** the message sits at the field, not only in a summary at the top.

## Report format
```markdown
# State coverage report
Components checked: N · Gaps: Critical n · Major n · Minor n

## <Component> (`path/to/file`)
Kind: <kind>

| State | Status | Where / note |
|---|---|---|
| default | ✓ | `src/Button.tsx:12` |
| focus | ⚠ | `src/Button.tsx:30` ring identical to hover |
| loading | ✗ | no in-flight indicator |
| disabled | n/a | never disabled by design |

### Gaps
1. **Critical · error**: fetch failure leaves the spinner forever (`src/List.tsx:44`). Show an inline error with Retry.
2. **Major · focus**: focus matches hover. Add a 2px outline on `:focus-visible` only.

### Global checks
- Dead ends: ✗ (gap 1) · Colour-only state: ✓ · Touch targets: ✓ · Layout shift: ✓ · Reduced motion: n/a
```

A strong gap names the state, the consequence and the fix shape: "empty: 'No items' with no action, so the user
has no way forward; add a 'Create item' button", not "empty state needs work".
