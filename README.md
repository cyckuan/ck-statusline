# [CK-CCSL] Claude Code Status Line

A Claude Code plugin that displays a custom status line with a company badge, context utilisation, session tokens, system metrics, and git context. Automatically switches between dark and light colour schemes. Cross-platform (Linux, macOS, Windows).

![CK Statusline](assets/ck-statusline.png)

## Elements (left to right)

### Company Badge

![Badge](assets/el-badge.png)

A configurable company name rendered on a coloured background. Supports inline ANSI codes for per-character styling. Separated from the rest of the statusline by a space (no pipe separator).

**Why:** Gives visual brand identity to your terminal, making it immediately obvious which organisation's environment you're working in — useful when switching between personal and work contexts.

### Context Utilisation Bar

![Context Bar](assets/el-context.png)

A 10-character progress bar showing how much of the context window has been consumed. The percentage accounts for a 16.5% auto-compaction buffer — the bar represents usable context, not raw remaining percentage.

**Why:** Context exhaustion triggers automatic compaction which summarises earlier conversation, potentially losing nuance. Knowing how full the window is lets you decide when to start a fresh session or break complex work into smaller conversations.

**Traffic light colours:**

![Context bar colour levels](assets/context-colours.png)

| Colour | ANSI Code | Default Range | Meaning |
|--------|-----------|---------------|---------|
| Green | `[32m` | 0–39% | Plenty of room |
| Yellow | `[33m` | 40–59% | Moderate usage |
| Orange | `[38;2;255;165;0m` (true colour) | 60–79% | Getting full, consider wrapping up |
| Red | `[1;31m` (bold) | 80–100% | Near compaction, expect summarisation soon |

**Configurable thresholds:** The transition points between colours are set in `config/colors.json` under `context_bar.thresholds` as an array of three values `[green→yellow, yellow→orange, orange→red]`. The defaults are `[40, 60, 80]`. For example, to shift to a more conservative scheme that warns earlier:

```json
"thresholds": [30, 50, 70]
```

### Model

![Model](assets/el-model.png)

The current Claude model name and version, parsed from the model ID (e.g. `claude-opus-4-6` becomes `opus 4.6`; a date suffix is dropped, so `claude-sonnet-4-20250514` becomes `sonnet 4`). Falls back to the display name if the ID format is unrecognised.

The context window the session really has follows in brackets: `opus 5.5 [400k]`, `opus 5.5 [1M]`, the same figure `/context` shows. Claude Code's `context_window.context_window_size` is the model's full window (1M for Opus 5.5 even when the session is held to 400k), so the status line works the real window out from `total_input_tokens` and `used_percentage`, which is of the real window, and keeps the last one per session (`config/context-window.json`). Before the first reply of a session it shows no bracket rather than a wrong one.

**Why:** Different models have different capabilities, speed, and cost profiles. At a glance you can confirm you're on the right model for the task — avoiding accidentally burning expensive Opus tokens on a simple question better suited to Haiku.

### Agent Count

![Agents](assets/el-agents.png)

Agents dispatched this turn / total agents dispatched this session. Parsed from the session transcript file by counting `Agent` tool calls. Only shown when total is greater than zero.

**Why:** Subagents run concurrently and consume tokens independently. Tracking how many have been launched helps you gauge parallelism, estimate cost, and understand why CPU/memory might be spiking.

### Session Cost

![Cost](assets/el-cost.png)

Estimated session cost in USD, calculated from token usage with model-specific rates. Uses the harness-provided `cost.total_cost_usd` when available, otherwise estimates from transcript token counts with proper cache billing (cache reads at 0.1x, cache writes at 1.25x).

**Rates come from [ck-costmanager](https://github.com/cyckuan/ck-costmanager)**, which keeps the master model price table (`config/modelcost.json`). The status line reads ck-costmanager's table when it is on the machine (`CK_COSTMANAGER_ROOT`, `~/cc/tools/ck-costmanager`, or the newest installed ck-costmanager plugin). This plugin's own `config/modelcost.json` is only a fallback; the tests check that it still matches the master. Change prices in ck-costmanager, then copy its table here.

**Why:** Tokens are abstract — dollars are immediately understandable. Seeing `$4.23` lets you intuitively judge whether the current conversation is worth continuing or whether to start fresh.

**Notifications:**

| Level | Threshold | Effect |
|-------|-----------|--------|
| Normal | < $5 | ![Cost](assets/el-cost.png) |
| Warning | >= $5 | ![Cost warn](assets/el-cost-warn.png) bold yellow |
| Critical | >= $20 | ![Cost critical](assets/el-cost-critical.png) blinking bold red |

Thresholds configurable in `config/layout.json` under `notifications.cost_warn` and `notifications.cost_critical`.

### Session Elapsed

![Elapsed](assets/el-elapsed.png)

Time since the first transcript entry in the current session. Formatted as `Xs`, `Xm`, `XhYm`, or `Xh`.

**Why:** Awareness of how long you've been in a session helps you decide when to take a break, wrap up, or start fresh before context gets too bloated.

### Tool Calls

![Tools](assets/el-tools.png)

Total number of tool invocations this session (Read, Edit, Bash, Agent, etc.).

**Why:** A proxy for how much work has been done. High tool counts in a short time indicate intense activity. Also useful for comparing productivity across sessions.

### Tokens

![Tokens](assets/el-tokens.png)

Three token metrics:

- **`cum`** — running cumulative total across all sessions. Persisted to `config/cumulative-tokens.json` and never reset by `/clear`.
- **`ses`** — current session total (input + output) from the transcript file.
- **`i:o`** — input-to-output token ratio (rounded to nearest integer). High ratios (e.g. 400+) are normal in long conversations since each turn re-sends the full context.

Token values are formatted as `k` (thousands) or `M` (millions). Input includes `input_tokens`, `cache_creation_input_tokens`, and `cache_read_input_tokens`.

**Why:** Tokens directly correlate to cost. The cumulative counter lets you track spend across an entire working day even through `/clear` resets. The i:o ratio reveals whether your conversation is efficient (low ratio = more output per input) or whether the growing context is dominating cost (high ratio = re-sending large context for small responses).

### CPU %

![CPU](assets/el-cpu.png)

Current system CPU utilisation with an 8-reading sparkline history (`▃▅▃▄▅▆▅▄`) showing the recent trend, coloured with traffic-light thresholds. Platform-specific:
- **Linux**: sampled over 100ms from `/proc/stat`
- **macOS**: via `top -l 1`
- **Windows**: via `wmic cpu get loadpercentage`

**Why:** Claude Code operations (builds, tests, linters) compete for CPU with the rest of your system. The sparkline reveals whether high CPU is a spike or sustained — a sustained plateau signals heavy background work and you should wait before launching more parallel agents.

### Memory

![Memory](assets/el-memory.png)

System memory usage as percentage and absolute GB used, with an 8-reading sparkline history showing the trend, coloured with traffic-light thresholds. Platform-specific:
- **Linux**: `/proc/meminfo` (MemTotal minus MemAvailable)
- **macOS**: `sysctl hw.memsize` + `vm_stat`
- **Windows**: `wmic OS get FreePhysicalMemory,TotalVisibleMemorySize`

**Why:** Memory pressure causes swap thrashing which dramatically slows everything. The sparkline shows whether memory is climbing steadily (leak or accumulation) or stable — helping you decide whether to close other applications or avoid memory-heavy operations.

### Working Directory

![CWD](assets/el-cwd.png)

Basename of the current working directory. Inside tmux, when the pane has a focus (`@focus`, set by agent-gm's `/fetch` and `/agm`), the focus is shown instead, with the folder in brackets when it differs: `agent-md (in agent-gm)`. A session's folder can drift while it works in another project; its focus says what it is for.

**Why:** Claude Code can change directories during tool execution. A quick glance confirms which project you're in without running `pwd` — essential when managing multiple repositories.

### Git Branch

![Branch](assets/el-branch.png)

Current HEAD branch name. Only shown when the cwd is inside a git repository.

**Why:** Prevents accidentally committing to the wrong branch. One glance confirms you're on your feature branch rather than `main` before asking Claude to make changes.

### Git Remote URL

![Remote](assets/el-remote.png)

The `origin` remote URL. Only shown inside a git repository.

**Why:** Confirms which upstream you're pushing to — critical when working across forks, or when a repo has both personal and organisation remotes configured.

### Commits Behind

![Behind](assets/el-behind.png)

Number of commits the local branch is behind `origin/<branch>`. Only shown when greater than zero — indicates a `git pull` is needed.

Note: uses locally cached remote refs. Run `git fetch` to update.

**Why:** Working on a stale branch leads to merge conflicts. This early warning lets you pull before diverging further — saving painful rebases later.

## Colour Configuration

Edit `config/colors.json` to customise colours. The file contains separate `"dark"` and `"light"` schemes — the script auto-selects based on Claude Code's current theme (`output_style.name`). Any theme name containing "light" uses the light scheme; everything else uses dark.

Values are ANSI escape code suffixes (everything after `\x1b`).

```json
{
  "company": {
    "text": "[1;97m88",
    "background": "[44m"
  },
  "dark": {
    "context_bar": { "green": "[32m", "yellow": "[33m", "red": "[1;31m" },
    "tokens": { "label": "[2m", "value": "[97m" },
    "agents": "[1;95m",
    "cpu": { "label": "[2m", "value": "" },
    "memory": { "label": "[2m", "value": "" },
    "cwd": "[36m",
    "git_branch": "[1;96m",
    "git_remote": "[2m",
    "git_behind": "[33m",
    "separator": "[2m",
    "reset": "[0m"
  },
  "light": {
    "context_bar": { "green": "[32m", "yellow": "[38;5;208m", "red": "[1;31m" },
    "tokens": { "label": "[90m", "value": "[30m" },
    "agents": "[1;35m",
    "cpu": { "label": "[90m", "value": "[30m" },
    "memory": { "label": "[90m", "value": "[30m" },
    "cwd": "[1;34m",
    "git_branch": "[1;36m",
    "git_remote": "[90m",
    "git_behind": "[38;5;208m",
    "separator": "[90m",
    "reset": "[0m"
  }
}
```

### Company badge

The `company.text` field supports inline ANSI codes using `[` as the escape prefix:

```json
"text": "[1;97mA[22;37mCME"
```

This renders **A** in bold bright white and `CME` in grey. Set `"text": ""` to disable the badge entirely.

### Common ANSI codes

| Code | Effect |
|------|--------|
| `[30m`–`[37m` | Standard colours (black, red, green, yellow, blue, magenta, cyan, white) |
| `[90m`–`[97m` | Bright colours |
| `[40m`–`[47m` | Standard background colours |
| `[1m` | Bold |
| `[2m` | Dim |
| `[3m` | Italic |
| `[4m` | Underline |
| `[22m` | Normal intensity (cancel bold/dim) |
| `[38;5;Nm` | 256-colour foreground (N = 0–255) |
| `[48;5;Nm` | 256-colour background |
| `[38;2;R;G;Bm` | True colour RGB foreground |
| `""` | No styling (inherits terminal default) |

## Layout Configuration

Edit `config/layout.json` to control element ordering, display mode, and notification thresholds.

```json
{
  "mode": "verbose",
  "order": [
    "badge", "context", "model", "agents", "cost",
    "elapsed", "tools", "tokens", "cpu", "memory",
    "cwd", "branch", "remote", "behind"
  ],
  "compact": {
    "exclude": ["tokens", "remote"]
  },
  "notifications": {
    "cost_warn": 5.00,
    "cost_critical": 20.00,
    "context_warn": 70,
    "context_critical": 90,
    "memory_warn": 80,
    "memory_critical": 95
  }
}
```

### Mode

- **`verbose`** — show all elements in the configured order
- **`compact`** — hide elements listed in `compact.exclude`

Toggle mid-session with `/cssl more` or `/cssl less`.

![Verbose vs Compact](assets/modes.png)

### Order

Rearrange the `order` array to change the left-to-right position of elements. Remove an entry to hide it entirely.

### Notifications

When a metric crosses its warning threshold, the value turns bold yellow. At the critical threshold, it blinks bold red. Set thresholds to `999` to effectively disable them.

## Platform Support

| Platform | CPU | Memory | Agent Count | Git |
|----------|-----|--------|-------------|-----|
| Linux | `/proc/stat` | `/proc/meminfo` | `grep` + `tac` | `git` CLI |
| macOS | `top -l 1` | `sysctl` + `vm_stat` | `grep` + `tail -r` | `git` CLI |
| Windows | `wmic cpu` | `wmic OS` | Pure Node.js | `git` CLI |

## Security

- All external inputs (transcript path, branch names) are shell-escaped before use in commands
- Branch names are validated against `/^[\w\-\/.]+$/` before interpolation
- Transcript paths must end in `.jsonl`
- Config file is read only from the plugin's own directory

## Installation

### Via marketplace (recommended)

```
/plugin marketplace add cyckuan/ck-statusline
/plugin install cssl@ck-statusline
```

Then add the statusline to your `~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "node \"~/.claude/plugins/marketplaces/ck-statusline/scripts/statusline.js\""
  }
}
```

### From git repository

Install directly from the GitHub repo:

```bash
claude plugin add --from git@github.com:cyckuan/ck-statusline.git
```

Or using HTTPS:

```bash
claude plugin add --from https://github.com/cyckuan/ck-statusline.git
```

Then add the statusline to your `~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "node \"~/.claude/plugins/ck-statusline/scripts/statusline.js\""
  }
}
```

Restart Claude Code. The status line appears on the next session.

### Manual clone

1. Clone the repository:

```bash
git clone git@github.com:cyckuan/ck-statusline.git ~/.claude/plugins/local/ck-statusline
```

2. Add to your `~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "node \"~/.claude/plugins/local/ck-statusline/scripts/statusline.js\""
  }
}
```

3. Restart Claude Code. The status line appears on the next session.

### Running the tests

Run `python3 tests/test_scripts.py` (needs Node.js). It works in a temporary directory and never touches your real `~/.claude/settings.json`.

## Commands

### `/cssl more` / `/cssl less`

Toggle between verbose and compact display modes mid-session:

- **`/cssl more`** — verbose mode, shows all elements
- **`/cssl less`** — compact mode, hides elements listed in `compact.exclude` (default: `tokens`, `remote`)

The change takes effect on the next statusline refresh.

## Uninstallation

**From within Claude Code:**

Run the `/uninstall-statusline` slash command.

**From the terminal (marketplace install):**

```bash
node ~/.claude/plugins/marketplaces/ck-statusline/scripts/uninstall.js
```

**From the terminal (manual install):**

```bash
node ~/.claude/plugins/local/ck-statusline/scripts/uninstall.js
```

Both methods remove the `statusLine` entry from `~/.claude/settings.json`, reverting to no status line. To fully remove the plugin, also run:

```
/plugin marketplace remove ck-statusline
```

## Token Cost

This plugin adds **near-zero token overhead** to your sessions.

| Component | When | Token cost |
|-----------|------|------------|
| Status line | Every refresh | **0** — runs as a shell command outside the LLM context |
| Command registration | Session start | ~50 input tokens (command names/descriptions in system prompt) |
| `/cssl more` or `/cssl less` | On invocation | ~200 input + ~50 output tokens |
| `/uninstall-statusline` | On invocation | ~150 input + ~50 output tokens |

The status line itself is executed by the Claude Code harness — it pipes session metadata to `node statusline.js` via stdin and renders the output directly in the terminal. The LLM never sees it.

The only recurring cost is ~50 tokens per conversation turn for the two command descriptions in the system prompt. The slash commands themselves are one-shot costs that only occur when you explicitly invoke them.

This plugin has no hooks, no agents, and no skills — nothing that injects into the LLM context on every turn or tool call.

## Conditional Display

Elements that may be absent or zero are omitted:

- Company badge: hidden if `company.text` is empty
- Context bar: hidden if no remaining percentage provided
- Agents: hidden when total is 0
- Cost: hidden when $0
- Elapsed: hidden if no timestamp found in transcript
- Tools: hidden when count is 0
- Tokens: hidden if no transcript path or file unreadable
- Git branch/remote/behind: hidden when cwd is not inside a git repository
- Commits behind: hidden when up to date (0 behind)

## Buttons

Inside tmux the status line ends with `[X] | [C] | [A]`: clear, compact, and bring up agent-gm (`/clear`, `/compact`, `/agm`). Claude Code's status line cannot take clicks, so `scripts/tmux-buttons.conf` binds a mouse click on those words to `scripts/button-click.sh`, which types the command into the pane. Load it with `tmux source-file ~/cc/tools/ck-statusline/scripts/tmux-buttons.conf` (add that line to your tmux config to keep it). `CK_BUTTONS=0` hides the buttons.
