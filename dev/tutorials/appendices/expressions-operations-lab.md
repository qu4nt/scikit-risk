# Appendix B: Safe expressions and operations lab

## What you will build

This lab is a complete tour of the safe expression language and the operation registry. You will evaluate every safe operator, constant and whitelisted function, call all 25 registered operations, map node names to expression and operation parameters, compare vectorized and `rowwise=True` formulas, and verify the exact errors produced by invalid expressions. The companion checkpoint is [`lab-02-expressions-operations.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-02-expressions-operations.py>).

## Learning goals

By the end of this lab you will be able to:

- write safe model formulas with arithmetic, comparisons, boolean logic, conditionals and whitelisted math/finance functions;
- explain why Python `eval` is never used and how the AST validator rejects unsafe constructs before sampling begins;
- call every built-in registered operation and distinguish their arity and vectorized semantics;
- map external node names to formula variables and operation parameters;
- choose between vectorized and row-wise evaluation and explain injected deterministic `rng` behavior; and
- recognize and fix the common expression, mapping, arity and row-wise errors.

## Theory in context

A model formula is an **expression** evaluated over spreadsheet-like scalar or NumPy-array values. The engine evaluates all nodes in topological order and passes a chunk of simulation observations to vectorized nodes; formulas are therefore NumPy-aware and normally return an array of the same length as the chunk. A row-wise node is invoked once per observation with scalar or per-observation values and is the right choice for ragged arrays, Python objects, or a callable that needs a deterministic random generator.

The safe expression language is deliberately smaller than Python. It is parsed with Python's `ast` module and validated by a strict walker before any node value is read. `eval` and `exec` are never called. Only the operators, constants, functions and registered operation names listed below are permitted; attribute access, subscripting, imports, lambdas, comprehensions, container literals, f-strings, assignment expressions, starred arguments and keyword unpacking are rejected with an `UnsafeExpressionError` (or `ExpressionSyntaxError`) carrying the source expression and a 1-based position. See [`skrisk.expressions`](<https://qu4nt.github.io/scikit-risk/dev/api.html>), the [row-wise operations guide](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>) and the [Monte Carlo theory page](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>).

### Mapped inputs and evaluation order

`Model.add_formula(name, expression, incoming_nodes)` accepts either a mapping from expression variable names to model node names, for example `{"sale_price": "price", "unit_cost": "cost"}`, or a positional sequence that is zipped with the expression's referenced variables. Variables not listed in the mapping default to nodes of the same name. Expressions can only reference other non-output nodes; output nodes are terminal and cannot be inputs. Operations accept the same mapping forms, but the keys are *parameter names* of the operation (`{"a": "revenue", "b": "cost"}` for `subtract`).

### Row-wise formulas and operations

When `rowwise=True`, a formula expression is evaluated once per observation. Scalar inputs stay scalars and array-valued predecessors supply one element per observation, so a row-wise expression can produce a scalar array (or, for a custom callable, objects/ragged arrays). For ordinary numeric arithmetic a row-wise formula and its vectorized counterpart should produce equal values; prefer vectorized formulas unless per-observation logic or ragged data requires row-wise execution. A row-wise callable may declare a keyword-capable `rng` parameter not already supplied by its input mapping. The engine injects a fresh `numpy.random.Generator` derived from `observation_rng(seed, node_name, observation_index)`. Never use NumPy's global random state in a row-wise callable. Required `rng` parameters on a non-row-wise node fail validation with a signature mismatch message pointing to `rowwise=True`; `competing_bids` raises `InvalidParameterError` directly if called without an injected generator.

## Registered operations

The registry is available as `OPERATION_REGISTRY`, `available_operations()`, `get_operation(name)` and `operation_to_dict()`/`operation_from_dict()`. Each registry entry is an `OperationSpec` exposing `name`, `function`, `parameters`, `description`, `to_dict()`, `to_reference()`, `from_dict()` and callable behavior. All 25 built-in operations are listed below; custom registration is covered in the [extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>).

| Operation | Parameters | Vectorized behavior and example |
| --- | --- | --- |
| `competing_bids` | `param_competitors`, `num_competitors`, `base_bid`, injected `rng` | Row-wise ragged triangular bids: `competing_bids({"left": 0.9, "mode": 1.3, "right": 1.8}, 4, 10_000, rng=rng)` |
| `beats_competing_bids` | `competing_bids`, `my_bid` | Row-wise win indicator for the cheapest competitor bid: `beats_competing_bids([10, 12], 11) == False`; an empty bid array returns `True` |
| `add` | `a`, `b` | Elementwise addition: `add(2, 3) == 5` |
| `subtract` | `a`, `b` | Elementwise `a - b`: `subtract(7, 4) == 3` |
| `multiply` | `a`, `b` | Elementwise product: `multiply(3, 4) == 12` |
| `divide` | `a`, `b` | Elementwise true division: `divide(7, 2) == 3.5` |
| `power` | `a`, `b` | Elementwise exponentiation: `power(2, 5) == 32` |
| `abs` | `a` | Elementwise absolute value: `abs(-4) == 4` |
| `sqrt` | `x` | Elementwise square root: `sqrt(9) == 3` |
| `exp` | `x` | Elementwise exponential: `exp(0) == 1` |
| `log` | `x`, optional `base` | Natural or base-specific logarithm: `log(100, base=10) == 2` |
| `floor` | `x` | Elementwise floor: `floor(1.9) == 1` |
| `ceil` | `x` | Elementwise ceiling: `ceil(1.1) == 2` |
| `round` | `x`, optional `ndigits=0` | Elementwise rounding: `round(1.26, ndigits=1) == 1.3` |
| `negate` | `a` | Elementwise negation: `negate(3) == -3` |
| `minimum` | `a`, `b` | Binary elementwise minimum: `minimum(2, 5) == 2` |
| `maximum` | `a`, `b` | Binary elementwise maximum: `maximum(2, 5) == 5` |
| `min` | `*values` | Variadic elementwise minimum: `min(4, 2, 7) == 2` |
| `max` | `*values` | Variadic elementwise maximum: `max(4, 2, 7) == 7` |
| `sum` | `*values` | Variadic elementwise sum: `sum(1, 2, 3) == 6` |
| `mean` | `*values` | Variadic elementwise arithmetic mean: `mean(2, 4, 6) == 4` |
| `clip` | `x`, `lower`, `upper` | Clamp values: `clip(5, 0, 3) == 3` |
| `where` | `condition`, `if_true`, `if_false` | Elementwise selection (lazy for scalar conditions): `where(True, 1, 2) == 1` |
| `npv` | `rate`, `cash_flows` | Net present value of periodic flows; rates must be finite and greater than `-1` |
| `irr` | `cash_flows`, optional `guess=0.1`, `tol=1e-7`, `max_iterations=100` | Internal rate of return; requires a sign change and solves `npv(rate, flows) == 0` |

`competing_bids` and `beats_competing_bids` are designed for the row-wise Miller bidding workflow (Chapter 4 of the [flagship tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/04-rowwise-festival.html>)). The other built-ins work on scalars or NumPy arrays; `min`, `max`, `sum` and `mean` accept any number of positional or named arguments and raise `ValueError` when called without any. `npv` treats the last axis as periods and accepts scalar or array rates and 1-D or 2-D cash-flow arrays; `irr` returns a scalar for 1-D flows and an array for 2-D flow rows.

## Safe expression grammar

### Operators, constants and control flow

| Category | Supported syntax | Example |
| --- | --- | --- |
| Arithmetic | `+`, `-`, `*`, `/`, `//`, `%`, `**` | `price * quantity + 1`, `2 ** 3`, `10 // 3`, `10 % 3` |
| Unary | `-`, `+`, `not` | `-x`, `+x`, `not flag` |
| Comparisons | `==`, `!=`, `<`, `<=`, `>`, `>=` | `0 <= x <= 1`, `region == "north"` |
| Boolean | `and`, `or` | `x >= -1 and x <= 1`, `x < -1 or x > 1` |
| Conditional | `a if condition else b` | `2 if x > 0 else -2` |
| Function calls | Direct calls to whitelisted names only | `clip(x, 0, 100)`, `where(x > 0, 1, 0)` |

Supported constants are `pi`, `e`, `tau`, `inf`, `nan`, `true`, `false` and `none`. Boolean operators and comparisons broadcast over arrays; `and`/`or` short-circuit scalar expressions. `where`, `ifelse` and `select` lazily evaluate only the selected branch for a scalar condition, so `where(False, 1 / 0, 2)` returns `2` without raising.

### Whitelisted functions

The following 47 function names are available in expressions (and registered operations not already in this list are also callable by their registry name, such as `add`, `subtract`, `multiply`, `divide`, `sum`, `mean` and `negate`):

| Category | Functions and behavior |
| --- | --- |
| Powers, roots and logs | `abs`, `sqrt`, `exp`, `expm1`, `log` (optional positional/keyword `base`), `log1p`, `log10`, `log2`, `power`, `pow`, `mod`, `sign` |
| Trigonometry and hyperbolics | `sin`, `cos`, `tan`, `arcsin`, `arccos`, `arctan`, `asin`, `acos`, `atan`, `arctan2`, `atan2`, `sinh`, `cosh`, `tanh` |
| Rounding | `floor`, `ceil`, `trunc`, `round` (optional `ndigits`) |
| Bounds and selection | `minimum`, `maximum`, `min`, `max`, `clip`, `clamp`, `where`, `ifelse`, `select` |
| Predicates and logic | `isnan`, `isfinite`, `isinf`, `logical_and`, `logical_or`, `logical_not` |
| Finance | `npv`, `irr` (write the flows into an input/variable, for example `npv(0.1, flows)`) |

```
import numpy as np

from skrisk import evaluate_expression

assert evaluate_expression("sqrt(9) + abs(-2)") == 5.0
assert evaluate_expression("log(100, 10)") == 2.0
np.testing.assert_array_equal(
    evaluate_expression("where(x > 0, x, -x)", {"x": [-2, 3]}),
    [-2, 3],
)
np.testing.assert_allclose(
    evaluate_expression("clip(x, 0, 2)", {"x": [0.0, 1.0, 4.0]}),
    [0.0, 1.0, 2.0],
)
flows = [-100.0, 30.0, 40.0, 50.0]
rate = evaluate_expression("irr(flows)", {"flows": flows})
assert (
    abs(evaluate_expression("npv(rate, flows)", {"flows": flows, "rate": rate})) < 1e-8
)
```

Expressions support list/tuple values passed from Python variables (converted to NumPy arrays), but list/tuple literals are not part of the expression grammar. To use `npv` or `irr` inside a model formula, define an input node holding a sequence of cash flows and reference it by name.

## Mapped inputs and row-wise semantics

```
from skrisk import Model, Normal

model = Model(seed=42, nsim=400)
model.add_input("price", 12.5)
model.add_input("unit_cost", 7.0)
model.add_input("fixed_cost", 200.0)
model.add_distribution("demand", Normal(mu=100.0, sigma=15.0, lower=50.0))
model.add_formula("revenue", "price * demand")
model.add_formula(
    "unit_margin",
    "sale_price - unit_cost",
    {"sale_price": "price", "unit_cost": "unit_cost"},
)
model.add_formula("variable_cost", "unit_cost * demand")
model.add_operation("gross_profit", "subtract", {"a": "revenue", "b": "variable_cost"})
model.add_formula("profit", "gross_profit - fixed_cost")
model.add_formula(
    "rowwise_profit",
    "clip(gross_profit - fixed_cost, 0, 1000)",
    rowwise=True,
)
model.add_output_formula("final_profit", "profit")
result = model.run()
assert result["unit_margin"] == 5.5
assert (
    abs(result["rowwise_profit"][0] - max(0.0, min(1000.0, result["profit"][0])))
    < 1e-12
)
```

For row-wise callables, map operation parameters explicitly and mark the node with `rowwise=True`:

```
import numpy as np
from skrisk import Model, observation_rng

model = Model(seed=42, nsim=400)
model.add_input("my_bid", 10_500.0)
model.add_distribution("num_competitors", "binomial", {"n": 4, "p": 0.5})
model.add_operation(
    "bids",
    lambda count, rng: rng.triangular(0.9, 1.3, 1.8, size=int(count)) * 10_000.0,
    {"count": "num_competitors"},
    rowwise=True,
)
model.add_operation(
    "win",
    "beats_competing_bids",
    {"competing_bids": "bids", "my_bid": "my_bid"},
    rowwise=True,
)
model.add_output_formula("profit", "where(win, 600, -400)")
result = model.run(chunk_size=17)
assert result["bids"].dtype == object
assert np.array_equal(
    np.array([len(item) for item in result["bids"]]),
    result["num_competitors"],
)
np.testing.assert_array_equal(
    result["bids"][0],
    observation_rng(42, "bids", 0).triangular(
        0.9, 1.3, 1.8, size=int(result["num_competitors"][0])
    )
    * 10_000.0,
)
```

The built-in `competing_bids` operation exposes the same ragged bid generator without writing a lambda; pass `rowwise=True` and a parameter mapping. In either form, repeated runs, different chunk sizes and shorter `nsim` prefixes preserve earlier observations, while changing the seed or renaming the node creates a new stream.

## Common pitfalls

This error reference lists the most common expression, mapping, operation and row-wise failure modes and their fixes:

| Symptom or exception | Example | Fix |
| --- | --- | --- |
| `ExpressionSyntaxError` with position | `"x +"` reports position 4; empty `"   "` is rejected | Fix the operator/operand or provide a non-empty expression |
| `UnsafeExpressionError` for disallowed construct | `"x.__class__"`, `"x[0]"`, `"[1, 2]"`, `"lambda x: x"`, `"import os"`, `"eval('1')"`, `"max(*x)"`, `"max(**x)"`, `"x @ y"` | Use only whitelisted syntax; move arbitrary Python into a registered operation |
| `UnsafeExpressionError` for unknown/disallowed function | `"open('/etc/passwd')"` lists allowed functions | Call a whitelisted function or register an operation explicitly |
| `UnknownVariableError` with variable name and position | `"x + missing * 2"` reports `variable="missing"`, position 5 | Add the node or map the variable in `incoming_nodes` |
| `ExpressionError` at evaluation time | `"1 / 0"` (division by zero), `"x < y"` with incomparable types, wrong arity in `sqrt(4, 2)` | Guard zero denominators with `where`, align types and pass the correct number of arguments |
| Model validation codes | `expression_syntax_error`, `unsafe_expression`, `unknown_variable`, `invalid_operation`, `invalid_expression` | Run `model.validate()` or `skrisk validate model.yaml --json` and read the node/path issues |
| Signature mismatch for `rng` | A required `rng` parameter on a node without `rowwise=True` | Set `rowwise=True` on that operation node |
| Missing/extra row-wise inputs | Operation mapping does not match its function signature | Align mapping keys with parameter names; check `OperationSpec.parameters` |
| `ValueError` from variadic operations | `min()`, `max()`, `sum()`, `mean()` called with no arguments | Supply at least one value |
| `ValueError` from finance helpers | `npv(-1, flows)`, `npv(nan, flows)`, `irr([1, 2, 3])`, short or non-1-D flows | Use a finite rate greater than `-1` and cash flows with both signs |

Model formulas are validated as soon as the model runs (and reported by `validate()` without sampling). The engine raises the most specific exception when all issues share one category (for example `ExpressionSyntaxError` or `UnsafeExpressionError`) or `ModelValidationError` containing the collected report when categories are mixed.

## Run it and interpret the result

```
uv run python examples/tutorials/appendices/checkpoints/lab-02-expressions-operations.py
```

Expected summary tokens:

```
Registered operations covered: 25/25
Safe expression functions covered: 47/47
Safe expression operators covered: True
Expression constants covered: 8/8
Mapped formula inputs: True
Rowwise formula matches vectorized: True
Rowwise built-in rng determinism: True
Expressions and operations lab OK
```

(The script also prints the number of expression error cases checked.)

## Build it from YAML and the CLI

The same formulas, mappings and operations serialize into portable YAML; quote expressions and use `inputs` for mapped formula variables or operation parameters:

```
format_version: 1
inputs:
  price: {value: 12.5}
  unit_cost: {value: 7.0}
  fixed_cost: {value: 200.0}
  base_bid: {value: 10000.0}
  my_bid: {value: 10500.0}
  param_competitors:
    value: {left: 0.9, mode: 1.3, right: 1.8}
distributions:
  demand:
    type: normal
    parameters: {mu: 100.0, sigma: 15.0}
    truncation: {lower: 50.0}
  num_competitors:
    type: binomial
    parameters: {n: 4, p: 0.5}
formulas:
  revenue: {expression: price * demand}
  variable_cost: {expression: unit_cost * demand}
  profit: {expression: gross_profit - fixed_cost}
operations:
  gross_profit:
    operation: subtract
    inputs: {a: revenue, b: variable_cost}
  competing_bids:
    operation: competing_bids
    inputs:
      param_competitors: param_competitors
      num_competitors: num_competitors
      base_bid: base_bid
    rowwise: true
outputs:
  final_profit: {expression: profit}
```

Validate and run a formula model with the CLI (see the [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>) and [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>)):

```
uv run skrisk validate model.yaml --json
uv run skrisk run model.yaml --output out/model --seed 42 --nsim 1000 --json
```

`validate` reports expression syntax, unsafe constructs and unknown variables with node names and document paths, returning exit code `1` for invalid models; a missing `--output` on `run` is a usage error with exit code `2`.

## Build it in the Workbench

The Workbench **Model structure editor** directly exposes formula validation, a variable picker, registered operation catalog, parameter mapping fields and a row-wise toggle; invalid expressions show the same node/path diagnostics as `validate()` and `skrisk validate`. Use the Workbench to inspect a checkpoint YAML after saving it, or author formulas and registered operations there. The Workbench cannot define new Python callables in the browser; custom registrations are a hybrid handoff covered in the [extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>) and the [parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>).

## Checkpoint

Compare your work with [`lab-02-expressions-operations.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-02-expressions-operations.py>) and run:

```
uv run python examples/tutorials/appendices/checkpoints/lab-02-expressions-operations.py
```

The checkpoint asserts that every operation, safe function, constant, operator family, mapped input, row-wise semantics and error category is exercised deterministically and leaves no files in the working directory.

## Exercises and further reading

Exercises:

1. **Write a conditional formula.** Create a model with an input `x` and an output formula using `where(x > 10, "high", "low")`; verify the resulting strings and then rewrite it with the `if/else` conditional syntax.
2. **Compare `min`/`maximum` and `clip`.** Use an array input and check the difference between `minimum(x, 5)`, `min(x, 5, 2)` and `clip(x, 2, 5)`.
3. **Test a finance formula.** Put cash flows in an input list, compute `npv` at rate `0.1` and `irr` in output formulas, and verify that the IRR produces an NPV near zero.
4. **Trigger and fix a signature mismatch.** Add a node that calls `competing_bids` without `rowwise=True` and inspect the validation report; then add `rowwise=True` and rerun.
5. **Verify mapped names in YAML.** Add a formula mapping `{"revenue":    "gross_revenue"}` and confirm the serialized `formulas` entry contains `inputs: {revenue: gross_revenue}`.

Further reading:

- [Row-wise operations guide](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>) and [festival contract chapter](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/04-rowwise-festival.html>)
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) (`skrisk.expressions`, `skrisk.operations`, `skrisk.model`)
- [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) and [deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>)
- [Extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>), [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>) and [capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>)
