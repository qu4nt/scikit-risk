# MCP server for AI clients

`skrisk mcp` lets an AI client such as Claude Code write, validate and run scikit-risk models through the [Model Context Protocol](<https://modelcontextprotocol.io/>). The client authors the YAML model; scikit-risk computes every number, with the same seeds and manifests as the [command-line interface](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>).

## Set up a client

Install the optional extra:

```
uv add "scikit-risk[mcp]"
```

Then register the server in your client, as shown below. Run the commands in your project and use the absolute path of the workspace directory, which must exist. The client starts and stops the server.

### Claude Code

```
claude mcp add scikit-risk -- uv run skrisk mcp --workspace /path/to/workspace
```

In a session, `/mcp` shows whether the server is connected.

### OpenCode

Add the server to `opencode.json` in your project. `command` is a single list with the program and its arguments:

```
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "scikit-risk": {
      "type": "local",
      "command": [
        "uv", "run", "skrisk", "mcp", "--workspace", "/path/to/workspace"
      ],
      "enabled": true
    }
  }
}
```

Check the connection with `opencode mcp list`, then start `opencode`.

This is the OpenCode 1.x format. OpenCode 2 places servers under `mcp.servers` and replaces `enabled` with `disabled`; see the [OpenCode MCP documentation](<https://opencode.ai/docs/mcp-servers/>).

### Pi

[Pi](<https://pi.dev>) 0.99 and later support MCP without extensions:

```
pi mcp add scikit-risk -- uv run skrisk mcp --workspace /path/to/workspace
pi mcp list
```

`pi mcp list` connects to the server and prints its tools. The command above registers the server for all your projects in `~/.pi/agent/mcp.json`. To register it only for the current project, use `pi mcp add --local`, which writes `.pi/mcp.json`; Pi reads that file only in projects you have trusted.

Pi cancels requests after 60 seconds by default. For slow models, set a higher `timeout`, in seconds:

```
{
  "mcpServers": {
    "scikit-risk": {
      "command": "uv",
      "args": ["run", "skrisk", "mcp", "--workspace", "/path/to/workspace"],
      "timeout": 300
    }
  }
}
```

In a session, `/mcp` shows the server status, and `/reload` applies configuration changes.

### Other clients

Many clients accept this configuration. `--directory` is needed when the client does not start in your project:

```
{
  "mcpServers": {
    "scikit-risk": {
      "command": "uv",
      "args": [
        "run", "--directory", "/path/to/project",
        "skrisk", "mcp", "--workspace", "/path/to/workspace"
      ]
    }
  }
}
```

### Run it from a repository checkout

To use a local clone instead of an installed package, point `uv` at the checkout. For example, in Claude Code:

```
claude mcp add scikit-risk -- \
  uv run --frozen --directory /path/to/scikit-risk --extra mcp \
  skrisk mcp --workspace /path/to/workspace
```

In other clients, replace the `uv run skrisk mcp` command with the same `uv run` command and options.

- `--directory` selects the checkout, so use absolute paths for both directories.
- `--frozen` uses `uv.lock` as it is and never rewrites it.
- The server runs the code in the checkout. Restart the client after changing it.
- The repository pins Python 3.15. If `uv` only finds a 3.15 pre-release and the server fails to start with a `pydantic_core` import error, add `--python 3.14` after `--frozen`.

The first start installs the dependencies and can be slow. To install them beforehand, run:

```
uv run --frozen --directory /path/to/scikit-risk --extra mcp skrisk --version
```

## Ask for a model

Ask in plain language. For example: "Model a project whose cost is triangular between 9,000 and 15,000 with mode 10,000 and a bid of 10,500. What is the probability of losing money?"

## Tools

| Tool | Purpose | Writes files |
| --- | --- | --- |
| `list_catalog` | Distributions, operations and a starter model | No |
| `list_models` | YAML files saved in the workspace, up to the 50 most recent | No |
| `read_model` | YAML and validation errors of a saved model (up to 256 KiB) | No |
| `validate_model` | Check model YAML and return located errors | No |
| `save_model` | Validate and save a model; keeps existing files unless `overwrite` is true | Yes |
| `run_model` | Simulate a saved model into a new or empty directory (default `runs/<model>-NNN`) | Yes |
| `summarize_run` | Statistics, VaR/CVaR and threshold probabilities of a finished run | No |
| `compare_scenarios` | Compare declared or ad hoc scenarios | No |

`save_model` stores the canonical form of the model, so YAML comments are lost when it overwrites a file you wrote by hand.

The server also exposes these resources:

- `skrisk://schema`: the JSON Schema of the [model format](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>).
- `skrisk://examples/<name>`: example models. Installed packages include only `starter`; a repository checkout also serves the models in `examples/models/`.

## Limits and safety

- Every path is confined to the workspace. Paths that leave it are rejected.
- Tools open only files with `format_version` as a top-level key, so the content of other YAML files in the workspace, such as application settings, is not sent to the client. `list_models` does show their paths.
- A failed run removes the directories it created. If `output_dir` already existed, nothing in it is deleted and the error says that partial files may remain.
- Formulas use the safe expression language; models cannot run Python code.
- `--max-nsim` limits simulations per tool call (default 100,000). Scenario comparisons count the total across scenarios. There is no time limit, so lower this value for slow models.
- Tools return statistics and file paths. Samples stay in the run directory. Categorical nodes with more than 50 categories report only how many there are.
- One server saves, runs and compares models one at a time, even if the client sends calls in parallel. Two servers on the same workspace do not coordinate.
- The server keeps no model in memory. If you edit a model in the [Workbench](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) while a client edits the same file, the last save wins.

## Use it from Python

```
from skrisk.mcp_server import create_server

server = create_server("workspace", max_nsim=50_000)
server.run("stdio")
```
