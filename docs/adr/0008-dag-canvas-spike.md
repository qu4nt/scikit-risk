# ADR 0008: DAG canvas spike outcome (read-only custom Vue preview)

## Status

Accepted — 2026-12-24.

Open questions / maintainer confirmations:

- Revisit full drag-and-drop graph editing after node/parent coordinates become
  part of an optional editor view state or model layout metadata; for the MVP
  the node forms and read-only preview are authoritative.
- Evaluate a bundled Vue Flow or Cytoscape.js canvas as a future replacement if
  users need interactive graph layout/dragging beyond click-to-select.

## Context

P5-03 required a DAG preview/auto-layout view and a time-boxed spike embedding
a Vue-based graph canvas (for example Vue Flow or Cytoscape.js) as a NiceGUI
custom component. The workbench is Python-first and local-first, with a small
maintainer team and no separate frontend build chain. The model format stores
nodes, dependencies, formulas and validation semantics, but no node
coordinates or layout metadata.

The existing NiceGUI shell supports custom Vue components by pairing a Python
`Element` subclass with a local `.js` module (`component='dag_canvas.js'`).
NiceGUI serves the module directly from the Python package, so no npm/Vite
toolchain or external CDN is needed at runtime.

## Decision

The spike implemented a lightweight custom Vue/SVG component
(`skrisk/ui/dag_canvas.py` + `skrisk/ui/dag_canvas.js`) rather than importing
Vue Flow or Cytoscape.js for the MVP. The component:

- renders `skrisk.services.build_model_graph` output: deterministic
  dependency-rank auto-layout, positions, node types, edges, invalid-edge
  annotations, cycle markers and per-node error/warning state;
- updates in place whenever structural edits change the in-memory draft model
  or validation report;
- emits a `selectNode` event when a node is clicked or activated with
  Enter/Space, selecting the node in the Python form editor;
- provides ARIA labels, focus-visible styling and readable legend/empty-state
  text without a separate TypeScript application;
- is rendered read-only; all tree edits (add, rename, configure, delete,
  dependencies, undo/redo) are performed through Python/NiceGUI forms and the
  service layer.

The decision is **read-only preview + form editing** for the MVP. Full
drag-editing was rejected for this iteration because:

- the portable model schema intentionally does not persist UI coordinates, so
  drag positions would be ephemeral or require a schema/editor-state decision;
- a bundled graph library (Vue Flow/Cytoscape.js) adds a JS dependency and asset
  packaging/build chain for a capability that structured Python forms and a
  deterministic preview already cover;
- drag editing creates more complex keyboard accessibility, event round-tripping
  and undo/redo semantics, while P5-03 requires core actions to be accessible
  and undoable now.

## Consequences

Positive:

- Zero new frontend dependencies or build tooling; the component ships as a
  small local JS asset inside the Python package and works offline.
- Auto-layout, graph payload and validation annotations stay UI-independent and
  unit-testable in `skrisk.services`; NiceGUI only renders props.
- Graph interactions are limited to node selection, which integrates cleanly
  with forms, validation and undo/redo.
- The component boundary is isolated under `skrisk/ui/`; a future Vue Flow or
  Cytoscape.js replacement can keep the same `graph` prop / `selectNode` event
  contract.

Negative / trade-offs:

- Users cannot rearrange nodes by dragging; layout is deterministic/automatic.
- The graph is an SVG preview, not a full node-editing canvas; complex
  large-graph interactions (pan/zoom, selection marquee, edge dragging) are out
  of scope until a later spike.
- Browser end-to-end interaction coverage for the custom component is limited
  in this repository to the NiceGUI User fixture event round-trip and static
  accessibility assertions; a future Playwright/browser job can exercise the
  rendered SVG in a real browser without changing the component contract.

## References

- P5-03 issue: model editor for nodes, formulas and DAG visualization.
- ADR 0007: local-first UI architecture and NiceGUI service boundary.
- `skrisk/ui/dag_canvas.py`, `skrisk/ui/dag_canvas.js`,
  `skrisk.services.build_model_graph`.
- NiceGUI custom component documentation (`Element, component='...js'`).
- Vue Flow (<https://vueflow.dev/>) and Cytoscape.js
  (<https://js.cytoscape.org/>) as future candidates.
