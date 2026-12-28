# Row-wise operations and ragged values

Most model nodes are **vectorized**: they receive NumPy arrays for the current chunk and return a scalar or a one-dimensional array of matching length. Use `rowwise=True` when a calculation must run once per simulation observation, typically because it produces or consumes variable-length/ragged or arbitrary Python objects.

```
import numpy as np
from skrisk import Model


def competing_bids(num_competitors, param_competitors, base_bid, rng):
    size = int(num_competitors)
    if size <= 0:
        return np.array([])
    return rng.triangular(**param_competitors, size=size) * base_bid


def win_contract(competing_bids, my_bid):
    best = competing_bids.min() if competing_bids.size else np.inf
    return best > my_bid


model = Model(seed=42, nsim=2_000)
model.add_input("param_competitors", {"left": 0.9, "mode": 1.3, "right": 1.8})
model.add_input("base_bid", 10_000)
model.add_input("my_bid", 10_500)
model.add_distribution("num_competitors", "binomial", {"n": 4, "p": 0.5})
model.add_operation(
    "competing_bids",
    competing_bids,
    {
        "param_competitors": "param_competitors",
        "num_competitors": "num_competitors",
        "base_bid": "base_bid",
    },
    rowwise=True,
)
model.add_operation(
    "win_contract",
    win_contract,
    ("competing_bids", "my_bid"),
    rowwise=True,
)
result = model.run()
```

See [`examples/miller_rowwise.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/miller_rowwise.py>) for a complete runnable Miller bidding model combining row-wise ragged nodes with a final vectorized output.

## Semantics

- **Row-wise callables** are invoked once per observation. For that row, scalar-input dependencies provide their scalar value and array-valued dependencies provide the single per-observation element (for example one ragged NumPy array from an earlier row-wise node).
- **Return values:**
- If every observation returns a scalar (number, boolean, string, `None`), the node is stored as a one-dimensional NumPy array with the natural dtype and can be used by vectorized operations or summarised as usual.
- If any observation returns a list, array, dictionary or other non-scalar object, the node is stored as a one-dimensional `object` array containing the per-observation objects. Empty and variable-length arrays are supported; downstream vectorized callables receive the object array and downstream row-wise callables receive each element.
- **Broadcasting:** a vectorized node that depends on at least one array-valued dependency and returns a scalar has that scalar broadcast over the chunk. A vectorized node with only scalar inputs returns a scalar.
- Row-wise and vectorized nodes can be freely mixed in a model as long as outputs never feed other nodes. Vectorized callables must still be elementwise; operations that reduce across observations should be avoided in chunked models or implemented on a row-wise node after reducing to a scalar per observation.

## Deterministic randomness in row-wise callables

Row-wise callables may declare a keyword-capable parameter named `rng`. When `rowwise=True`, the engine injects a fresh deterministic `numpy.random.Generator` for each observation, derived from the model seed, the node name and the absolute observation index (`skrisk.rng.observation_rng`). Do not use NumPy's global random state inside row-wise functions.

This gives the same guarantees as distribution nodes:

- repeated runs with the same seed are identical;
- results are identical across chunk sizes and progress/cancellation settings;
- increasing `nsim` keeps the draws/values for earlier observations unchanged;
- adding/removing unrelated nodes does not change this node's stream;
- renaming the node creates a new stream.

For example:

```
def draw_normal(rng):
    return float(rng.normal())


model.add_operation("draw", draw_normal, (), rowwise=True)
```

Validation rejects required `rng` parameters on non-row-wise operations with a message pointing to `rowwise=True`; invalid arity and non-boolean `rowwise` values are reported by `Model.validate()` as well.

## Performance implications

Row-wise nodes execute a Python loop per observation. They are substantially slower than vectorized NumPy expressions and should be kept to the smallest part of the model that genuinely needs ragged, stateful or object-valued values. Keep bulk arithmetic, distributions, filtering and final aggregation in vectorized nodes.

Indicative measurement on a development container (timing varies by machine; benchmark your own models):

- 10,000 observations of a trivial row-wise scaling: \~38 ms vs \~0.8 ms vectorized (roughly 45–50× slower).
- 50,000 observations: \~188 ms vs \~2.4 ms vectorized (roughly 80× slower).

Practical guidance:

1. Prefer vectorized formulas for ordinary numeric calculations.
2. Use row-wise nodes only when producing/consuming ragged arrays, variable length lists, or per-observation Python objects.
3. Convert row-wise results back to scalars/arrays as early as possible (for example reduce each ragged bid array to `best_bid` inside a row-wise node, then use vectorized formulas for profit and summaries).
4. Measure with `time.perf_counter()` around `model.run()` and compare chunked sizes if needed; results remain identical for any `chunk_size`.

For worked examples of all 25 built-in operations, mapped inputs, row-wise formula semantics and common expression errors, see the [expressions and operations lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/expressions-operations-lab.html>). For a custom row-wise callable with deterministic `rng`, `OperationSpec` metadata and YAML registration caveats, see the [extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>).
