# Riverbend Coffee synthetic sales data provenance

`riverbend_sales.csv` is a **synthetic teaching dataset** created for the
Riverbend Coffee flagship tutorial. It does not describe a real business,
location, customer or supplier. The data are deterministic for a fixed seed
and are included so that modeling choices and later chapters (fitting,
calibration and backtesting) have a concrete, reproducible example.

## File identity

| Field | Value |
| --- | --- |
| File | `riverbend_sales.csv` |
| Generator | `generate_riverbend_sales.py` |
| Seed | `42` (`numpy.random.default_rng(42)`, PCG64) |
| Date range | `2024-01-01` through `2025-12-31` |
| Rows | `626` open selling days across 24 calendar months |
| Closed days | Mondays (cart preparation day) are omitted |
| Open days per week | Tuesday through Sunday |
| SHA-256 | `8f7b935592842c621306e76976abebb6b223ff21ca2df49922dc72f18ffcc94c` |

Regenerate or verify the committed file from the repository root:

```bash
uv run python examples/tutorials/coffee_cart/data/generate_riverbend_sales.py
uv run python examples/tutorials/coffee_cart/data/generate_riverbend_sales.py --check
```

The `--check` command regenerates the CSV in memory and fails with exit code 1
if the committed file is missing or differs.

## Generation model

The generator uses a fixed 24-month calendar window and a deterministic
NumPy random number generator. The main steps are:

1. Skip Mondays; keep Tuesday-Sunday open selling days.
2. Draw weather from `sunny` (55%), `cloudy` (30%) and `rainy` (15%).
3. Draw a seasonal temperature curve centered on 60°F with a 18°F annual
   amplitude, Normal noise with standard deviation 6°F, and a small weather
   shift; clip to `[18, 108]`°F and round to 0.1°F.
4. Compute expected daily cups from the base demand `58`, a gentle seasonal
   demand multiplier, a weekend multiplier (`1.18`), weather multipliers
   (`1.00`, `0.95`, `0.78`) and a bounded temperature multiplier
   `1 + 0.003 * (temperature_f - 60)` clipped to `[0.88, 1.14]`.
5. Add independent Normal demand noise with standard deviation `7.5` cups,
   round to the nearest integer and clip below at zero.
6. Draw daily catering requests from `Poisson(0.18)`.

The resulting file averages 58.6 cups per open day (standard deviation 12.2,
range 25-91). Sunny days average 62.7 cups, cloudy days 57.6 and rainy days
46.9; weekends average 65.4 versus 55.2 on weekdays. Those descriptive patterns
motivate the demand, weather, cost and spoilage assumptions in chapters 2-3,
while the data remain explicitly synthetic.

## Columns

| Column | Type | Units / values | Description |
| --- | --- | --- | --- |
| `date` | ISO date string | `YYYY-MM-DD` | Calendar date of the open selling day |
| `month` | string | `YYYY-MM` | Calendar month for grouping monthly summaries |
| `day_of_week` | string | Tuesday-Sunday | Day name (Mondays are closed and omitted) |
| `is_weekend` | integer | `0` or `1` | Whether the day is Saturday or Sunday |
| `weather` | string | `sunny`, `cloudy`, `rainy` | Synthetic daily weather category |
| `temperature_f` | number | degrees Fahrenheit | Synthetic daily high temperature |
| `cups_sold` | integer | cups/day | Synthetic cups sold on the open day |
| `catering_requests` | integer | requests/day | Synthetic catering inquiry count |

## Usage cautions

- Use the file for tutorial fitting and calibration examples only; do not cite
  it as empirical evidence about coffee demand.
- The dataset is independent of the simulation seed `42` in the model
  checkpoints; both use seed `42` for different deterministic streams.
- Do not edit the committed CSV by hand. Change the generator and provenance
  record together, then rerun `generate_riverbend_sales.py --check`.
