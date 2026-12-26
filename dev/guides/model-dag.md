# Model DAG representation and renderers

`skrisk.dag` is the shared, deterministic model-graph layer used by the Workbench DAG preview, the CLI graph workflow and report/tutorial diagram assets. It turns a `Model` into one JSON-safe payload (`ModelDAG`) with stable layered left-to-right layout and renders that same payload as terminal text, Mermaid, SVG or PNG without requiring Graphviz or another external binary.

## Build a shared DAG payload

```
from skrisk import Model, Normal, build_model_dag

model = Model(metadata={"title": "Coffee cart", "units": {"profit": "USD"}})
model.add_input("price", 4.5, "Price per cup")
model.add_distribution("demand", Normal(mu=120, sigma=15), "Daily cups")
model.add_formula("revenue", "price * demand", description="Daily revenue")
model.add_output_formula("profit", "revenue - 80")

dag = build_model_dag(model)
print(dag.title, len(dag.nodes), len(dag.edges))
print(dag.nodes[0].to_dict()["summary"])
```

`build_model_dag(model, report=None, *, title=None)` validates the model when no `ValidationReport` is supplied and returns a frozen `ModelDAG` containing:

- `nodes`: ordered `ModelDAGNode` entries with `id`, `name`, `node_type` (`input`, `distribution`, `formula`, `operation`, `output` or `missing`), `description`, deterministic `x`, `y`, `width`, `height`, `layer`, `order`, `rowwise`, `is_output`, `is_missing`, `value`, `distribution_type`, `parameters`, `truncation`, `expression`, `operation`, `inputs`, `dependencies`, `summary`, `unit`, validation flags (`has_error`, `has_warning`, `issue_codes`, `issues`) and `to_dict()`;
- `edges`: ordered `ModelDAGEdge` entries with `id`, `source`, `target`, mapped-input `label`, `invalid` and `cycle` flags plus deterministic SVG path coordinates (`path`, `label_x`, `label_y`) shared by every renderer;
- `width`, `height`, `error_count`, `warning_count`, `has_cycle`;
- `title`, `subtitle`, `description`, `metadata`, `units`, `validation` (structured error/warning issue payloads) and `layout` metadata;
- `legend`: the shared visual vocabulary for node kinds, badges and edges.

`ModelDAG.to_dict()` and `ModelDAG.from_dict()` round-trip the payload for JSON transport and tests. The historical `ModelGraph`, `ModelGraphNode`, `ModelGraphEdge` and `build_model_graph` names in `skrisk.services` remain as backward-compatible aliases over the same classes and builder.

### Compare two checkpoints

`diff_model_dags(previous, current, *, title=None)` compares two models or DAG payloads and returns a diff-annotated current graph. Every node and edge has a `diff_status` of `added`, `removed`, `changed` or `unchanged`; changed nodes/edges also record `diff_fields` (for example `expression`, `parameters`, `value`, `label`). Removed nodes and edges from the previous checkpoint are retained as ghost elements so all renderers can show removals, not only additions. The `diff` mapping on the returned payload includes `counts`, grouped `nodes` and `edges` lists, `node_changes`, `edge_changes` and convenience `added_nodes`/`removed_nodes`/`changed_nodes`/`unchanged_nodes` (and matching edge lists).

```
from skrisk import build_model_dag, diff_model_dags, load_model

previous = build_model_dag(load_model("checkpoints/step-01.yaml"))
current = build_model_dag(load_model("checkpoints/step-02.yaml"))
diff = diff_model_dags(previous, current)
print(diff.diff["added_nodes"], diff.diff["changed_nodes"])
```

All renderers add a diff legend, a readable change summary, status markers (`+` added, `-` removed, `~` changed, `=` unchanged) and visual highlighting when rendering a diff-annotated graph.

### Layout guarantees

The `layered-lr-v1` layout places dependency-free nodes in layer 0 and each dependent node one column to the right of its deepest dependency. Node order within a layer follows model declaration order (missing references are appended after declared nodes), columns are laid out left to right and rows top to bottom with fixed readable spacing, and edges are routed with deterministic cubic Bezier paths and spread ports. Disconnected components, ragged layers (columns with different node counts), cycles and missing references are all laid out without recursion limits or overlapping boxes. Rebuilding the same model produces identical coordinates and render output.

## Render the same model

```
from skrisk import render_model_dag

print(render_model_dag(dag, format="unicode"))
print(render_model_dag(dag, format="ascii"))
mermaid = render_model_dag(dag, format="mermaid", theme="light")
svg = render_model_dag(dag, format="svg", theme="light", show_params=True)
png = render_model_dag(dag, format="png", theme="brand", compact=True)
```

`render_model_dag(source, format="unicode", *, title=None, theme="light", show_params=True, compact=False, include_validation=True)` accepts either a `ModelDAG`, a `Model` or a serialized `ModelDAG.to_dict()` mapping (and returns `str` for text formats or `bytes` for PNG). Supported formats and aliases:

| Format | Output |
| --- | --- |
| `unicode` (aliases `text`, `terminal`, `term`) | Friendly Unicode terminal view with legend, layers, node summaries, output/rowwise/validation badges and edge list |
| `ascii` | Pure ASCII rendering of the same terminal structure for logs and restrictive terminals |
| `mermaid` (alias `mmd`) | Mermaid `flowchart LR` text with per-kind shapes/classes and deterministic node ids |
| `svg` | Standalone XML-escaped SVG with accessible `<title>`/`<desc>`, theme styling, print styles, legend, badges and routed edges |
| `png` | Raster PNG rendered with Matplotlib (no optional dependency beyond the base install) |

Options apply consistently across renderers:

- `theme`: `light`, `dark` or `brand` palette for Mermaid/SVG/PNG;
- `show_params`: include compact input values, distribution parameters and truncation, formulas and operation mappings; pass `False` for a parameter-free overview (node descriptions are used where available);
- `compact`: condensed layer/label content for dense graphs;
- `include_validation`: optionally suppress the validation summary and issue details while keeping node error/warning badges;
- `title`: optional diagram title override.

## Visual language

Node kinds have both a distinct shape and color (never color alone):

| Kind | Shape | Badge / summary |
| --- | --- | --- |
| `input` | Rectangle | Input value summary |
| `distribution` | Hexagon | Distribution name, parameters and truncation |
| `formula` | Parallelogram | Safe expression source |
| `operation` | Rounded rectangle | Registered operation and mapped inputs; `rowwise` badge when row-wise |
| `output` | Stadium | Terminal output badge and formula/operation summary |
| `missing` | Dashed rectangle | Missing dependency error badge |

Validation state is shown with `error` and `warning` badges, red/amber node outlines and `invalid`/`cycle` edge styling. Mapped operation inputs carry edge labels; multiple mappings between the same source and target are merged deterministically. Every renderer includes the model title and display metadata (`description`, authors, organization, units) where space permits, and the validation summary/issue list when enabled.

The Workbench `DagCanvas` consumes the same node dimensions, shapes, badges and precomputed edge paths from `ModelDAG.to_dict()`, and the Model page offers **Download DAG SVG** / **Download DAG PNG** actions using the same renderer. The `skrisk graph` CLI command renders this shared payload to the terminal or writes explicit Mermaid/SVG/PNG files.

Reports additionally stage `model_dag.svg` (vector) and `model_dag.png` (raster fallback), record a `model_dag` descriptor in `report.json` (title, caption, alt text, legend, node/edge counts, validation, asset paths and provenance) and render a **Model structure** section with a visual-language legend, node type summary, model structure table and provenance note. The same section and assets are included in consulting, technical and academic reports and reproducibility packages. Suppress or configure it with model report settings (`include_model_dag` / `model_dag`), brand-file `report` options, `include_model_dag=`/`model_dag=` arguments or the CLI `--model-dag/--no-model-dag` flags.

## Command-line usage

```
# Default friendly Unicode terminal DAG
uv run skrisk graph examples/models/miller.yaml

# Export deterministic docs/report assets to explicit paths
uv run skrisk graph examples/models/miller.yaml --format svg --output graph.svg
uv run skrisk graph examples/models/miller.yaml --format png --output graph.png --theme dark
uv run skrisk graph examples/models/miller.yaml --format mermaid --output graph.mmd   --no-params --compact

# Compare consecutive tutorial checkpoints with a diff legend and summary
uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml
uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml   --format svg --output dag-step-02-diff.svg

# Structured metadata/stats and diff payload for automation
uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml --json
```

The CLI streams text formats (`unicode`, `ascii`, `mermaid`, `svg`) to stdout when `--output` is omitted, never writes files implicitly, requires an explicit `--output` for binary PNG output, and supports `--title`, `--theme`, `--show-params/--no-params` and `--compact/--expand`. Invalid or missing model files return the standard exit code `1` with actionable issue diagnostics (or a JSON error payload). When `--format` is omitted and `--output` has a known suffix (`.svg`, `.png`, `.mmd`, `.mermaid`, `.txt`, `.ascii`), the format is inferred from the path.

Reports can also be configured with `skrisk graph`-compatible visual language; see the [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>) for the report bundle descriptor, asset layout and suppression controls.

For flagship tutorial checkpoints, `uv run python scripts/generate_tutorial_dags.py` auto-discovers `examples/tutorials/coffee_cart/checkpoints/*.yaml` and writes SVG, Mermaid, terminal text and `-diff` assets deterministically; `--check` verifies committed assets are current.

## Escaping, accessibility and determinism

- SVG text and attributes escape XML metacharacters and strip invalid control characters; Mermaid labels escape quotes, angle brackets, ampersands, `#`, pipes and newlines. User-provided metadata, descriptions, formulas and values are safe to render in docs and reports.
- SVG output is standalone and includes `role="img"`, `<title>`, `<desc>`, explicit `viewBox`, theme/print CSS and non-color shape/badge cues. PNG output follows the same layout and visual vocabulary.
- Layout, payload serialization and text outputs are deterministic for a given model and option set; golden snapshot tests cover Unicode text, Mermaid and SVG output, while PNG tests verify the raster signature, dimensions and repeatability.

## Related pages

- [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>) and [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>)
- [Public API and versioning](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>)
- [Row-wise operations](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>)
- [Tutorial authoring guide](<https://qu4nt.github.io/scikit-risk/dev/tutorials/authoring-guide.html>)
