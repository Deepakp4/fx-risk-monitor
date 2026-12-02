# Notebooks: learning the data hands-on

This folder is a **workspace for exploring the data yourself**, separate from the pipeline in `src/`.
Nothing here is imported by the app or the tests, so you can experiment freely.

| Notebook | What you learn |
|---|---|
| `01_meet_the_data.ipynb` | Open the DuckDB file, look at the raw rows, count them, reshape long → wide, chart prices, compute returns and volatility, compare Yahoo with the ECB. Six exercises, answers at the bottom. |

## Set up (once)

From the repo root:

```bash
pip install -r requirements.txt -r notebooks/requirements.txt
python -m src.load        # fetch 2 years of real data into data/fx.duckdb
```

No internet or the fetch fails? Skip `python -m src.load`: the notebook falls back to the
60-day CSV sample in `data/sample/` automatically.

## Open it

- **VS Code / Cursor:** open the `.ipynb` file, click **Select Kernel** (top right) and pick
  your Python environment. Run a cell with **Shift + Enter**.
- **Codespace:** same as VS Code (it's VS Code in the browser).
- **Browser:** `jupyter lab` from the repo root, then open `notebooks/`.

Tip: **Kernel → Restart and Run All** re-runs everything from the top. Do this if
something looks odd: a cell run out of order is the most common notebook bug.

## Your own work

Make your own notebooks here too (for example `my_scratch.ipynb`). Ideas for next steps
are at the end of notebook 01.

Note: notebooks save their output (tables, charts) inside the file. Keep that small: only
the committed `data/sample/` CSV may go on GitHub as raw data (see CLAUDE.md).
