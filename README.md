# MindStrat MCP

<!-- mcp-name: io.github.MindStrat-AI/mindstrat-mcp -->

**Run the whole MindStrat workflow from your AI assistant — from idea to live trading, in one conversation.**

[MindStrat](https://mindstrat.ai) is a Windows desktop app for building, testing and running crypto trading strategies. This MCP server lets your AI assistant drive every section of it: market data, strategy creation, backtests, optimization with robustness tests, validation, portfolios and live trading. Everything the assistant does shows up on the same screens you use.

Describe what you want in plain language. Your assistant downloads the data, writes and backtests the strategy with real costs, sets up the optimization, validates the finalists and deploys to demo or live when you decide. The logic and the risk stay yours.

It is a standard MCP server that runs locally, so it works with any assistant that supports MCP and can run local servers: Claude Code, Claude Desktop, Codex, Grok Build, Gemini CLI, GitHub Copilot and more. Setup for each is below.

[Install](#install) · [What it can do](#what-your-assistant-can-do) · [Safety](#you-stay-in-control) · [Troubleshooting](#troubleshooting)

> Your assistant brings the reasoning. The app does the work — on your PC, where you can watch it.

---

## What your assistant can do

In a conversation, your assistant can do almost everything you do with the mouse, across every section of the app.

| Section | What the assistant does |
|---|---|
| **Market Assets** | Sees which data you have and its quality: missing candles, date range. Downloads candle history, extends it to the latest candle and fills gaps. |
| **Strategy Creator** | Writes the strategy in [MSF, MindStrat's strategy format](https://mindstrat.ai/features/strategy-format/), and loads it into your editor, where you see it. Backtests it with costs, adjusts parameters, runs it again and saves it to your library. Reads every trade and every fill: pyramids, partial closes, commission paid. |
| **Python analysis** | Runs its own analysis on your local data with pandas and pandas-ta, in an isolated kernel. |
| **Strategy Optimizer** | Builds the configuration from a saved strategy and tells you how many combinations it has. Sets the search method, objective, ranges, walk-forward (Hold-Out or rolling), Trade Monte Carlo, Market Monte Carlo and Intrabar. Starts, pauses, resumes and stops runs, and changes the number of workers. |
| **Validation** | Re-tests a strategy on data it never saw. Runs the finalist validation battery on a saved strategy exactly as it is, and the Market Monte Carlo, which re-runs it on altered price histories and answers three questions separately: does it hold on similar histories, does it survive the worst, is there an edge or is it luck. |
| **Strategy Manager** | Lists and filters strategies by metrics and robustness. Opens the detail, walks through an optimization's cycles with their Hold-Out and Monte Carlo results, promotes a cycle to a strategy, renames, marks favorites and deletes. |
| **Portfolios** | Builds portfolios from saved strategies and reads the combined book: metrics and each strategy's contribution. |
| **Live trading** | Lists what's running with its status, P&L, trades, events and last error. Deploys to demo or live on your exchange account, stops, changes order size and adds or withdraws capital. Every one of those actions is off by default. |

**62 tools**, grouped by the screen they drive. They call the same endpoints the app's own screens call, so the app owns every result. Nothing here recomputes a metric.

## From idea to live, in one place

1. **Data.** "Download ETHUSDT futures 1h history and check it for gaps."
2. **Strategy.** The assistant writes it in MSF and the code appears in your editor.
3. **Backtest.** Run at the commission you ask for, with every trade and fill readable.
4. **Optimization.** It sets up the run and waits for your OK before pressing Start, the same button you would.
5. **Validation.** Out-of-sample Hold-Out, rolling walk-forward, Monte Carlo on the trades and on the market, and Intrabar simulation.
6. **Portfolio.** Combine saved strategies and see what each one contributes.
7. **Deploy.** The same strategy goes to demo or live, with explicit confirmation.

The whole flow runs inside the app you already use. You chain whatever you need in plain language, on a strategy with any logic.

## Why not just ask a chatbot for a strategy?

Writing trading code is the easy part. The hard part is running it on real data with real costs, validating it, and taking it live without rewriting it. That is the part this server covers.

- **It drives the real app.** It works through the same actions as the app's screens, so the numbers your assistant reports are the ones you see.
- **It knows the rules.** MindStrat's manual is built in. It knows, for example, that an indicator like SuperTrend carries its state from bar to bar, so it has to be built the way the engine expects or the strategy can drift between the backtest and live.
- **Everything in plain sight.** The code it loads appears in your editor, the configuration it builds appears in the Optimizer, and cycles appear in the Manager. You can pause or stop from the app at any time.
- **It protects the numbers.** It sets real costs on every backtest and asks for Intrabar when a strategy exits on take-profit or stop-loss.
- **The assistant you already use.** Not another chat to learn.

---

## It ships with the manual

This is what separates it from a bare set of commands. Your assistant reads MindStrat's own documentation whenever it needs it, so it knows how each screen works, what every setting means, and how to write a strategy in the MSF format, which is designed so that it behaves in live the way it did in the backtest.

| | |
|---|---|
| `mindstrat://product-map` | What the app is and what each section does, the vocabulary of objects, and which state you share with the screen |
| `mindstrat://settings` | Every control that changes a result: units, defaults, and which defaults lie |
| `mindstrat://msf/parity` | The rule the MSF format exists to protect, and the Live-Readiness Audit |
| `mindstrat://msf/canon` | The binding structure of a strategy and the full engine API |
| `mindstrat://msf/runtime-constraints` | What the runtime rejects, and why |
| `mindstrat://msf/template` | The annotated skeleton |
| `mindstrat://msf/examples` | Nine complete worked strategies |
| `mindstrat://msf/visualization` | The chart series schema |
| `mindstrat://tools` | The tool catalogue, by screen |

---

## Install

You need three things:

1. **The MindStrat desktop app** (Windows), installed, **running** and signed in. This server talks to the app's local backend; it does nothing on its own. The MCP server is included in every plan; Pro on monthly billing starts with a 30-day free trial ([plans](https://mindstrat.ai/#pricing)).
2. **[uv](https://docs.astral.sh/uv/getting-started/installation/)**, which runs the server.
3. **An AI assistant that runs local MCP servers.**

It is a one-time setup. Pick your assistant:

**Claude Code**

```bash
claude mcp add mindstrat --scope user -- uvx --from git+https://github.com/MindStrat-AI/mindstrat-mcp mindstrat-mcp
```

Restart Claude Code and check it connected with `/mcp`. `--scope user` makes it available in every directory; without it Claude Code registers the server only for the folder you happened to be in.

**Codex**

```bash
codex mcp add mindstrat -- uvx --from git+https://github.com/MindStrat-AI/mindstrat-mcp mindstrat-mcp
```

Check it with `/mcp`.

**Grok Build** (terminal)

```bash
grok mcp add mindstrat -- uvx --from git+https://github.com/MindStrat-AI/mindstrat-mcp mindstrat-mcp
```

Check it with `/mcps`.

**Any other MCP client** — Claude Desktop, the Grok Build desktop app (formerly Cursor), Gemini CLI and others. Add this to the client's MCP configuration and restart it:

```json
{
  "mcpServers": {
    "mindstrat": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/MindStrat-AI/mindstrat-mcp", "mindstrat-mcp"]
    }
  }
}
```

In Claude Desktop the file is under Settings → Developer → Edit Config; in the Grok Build desktop app, `~/.cursor/mcp.json`; in Gemini CLI, `~/.gemini/settings.json`. If your client asks for a command instead of a config file (GitHub Copilot in VS Code, for example), add a command (stdio) server with `uvx --from git+https://github.com/MindStrat-AI/mindstrat-mcp mindstrat-mcp`.

### Don't have uv?

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new terminal afterwards so it lands on your PATH.

### Good to know

- The app has to be open. The server doesn't work on its own or in the cloud.
- Live trading and market data currently support Binance (Spot and USDⓈ-M futures). More exchanges are planned.
- Hold-Out Validation and Intrabar Simulation are in every plan; Trade Monte Carlo, Rolling Walk-Forward and Market Monte Carlo are part of the Pro and Elite plans.
- Browser and phone chats (ChatGPT, Gemini, Grok or Claude on the web) can't connect: they can't reach the app on your PC.
- There is one optimization at a time across the whole app.
- The Strategy Creator editor is shared between you and the assistant: it is a single session.

---

## Try it

With the app open, ask your assistant:

> What datasets do I have for BTCUSDT?

> Write a SuperTrend strategy on BTCUSDT 4h with an ADX filter, backtest it at 0.05% commission per side, and run the Live-Readiness Audit.

> Optimize the ATR multiplier and lookback of strategy 47, with a 70/30 hold-out and Trade Monte Carlo, at 0.05% per side. Set it up and let me check it before you start.

> Which of my saved strategies have more than 200 trades and a stable Trade Monte Carlo score?

> Which live strategies are running right now, and did any of them log an error?

The second one is the real test. The audit checks a strategy against the rules that keep its live behaviour in line with the backtest, which is the whole point of the format.

---

## You stay in control

- **No keys.** The server holds no credentials: it acts as whoever is signed in to MindStrat. Exchange keys can only be added in the app. The assistant can list them masked, but never create or delete them.
- **Live is off by default.** Deploying, stopping and resizing a live strategy, and moving its capital, are disabled unless you opt in by setting `MINDSTRAT_MCP_ALLOW_LIVE=1` in the server's environment. Even then, every one of them needs a separate confirmation on the call itself.
- **Nothing destructive without a yes.** Deleting data, strategies, optimizations or portfolios, and replacing the code in your editor, ask for explicit confirmation.
- **You review before it starts.** Configuring and starting an optimization are separate steps.
- **Stopping is not closing.** Stopping a live strategy tells it to stop deciding. It does **not** close an open position. Anything open stays open on the exchange, and its take-profit and stop-loss stop being watched. Close it yourself.

`environment="live"` trades real money on your own exchange account. `environment="demo"` simulates the fills on live exchange prices and sends no orders.

**Where your data goes.** The server runs on your PC and talks to your app over loopback. What the assistant reads is processed by your AI provider, like any AI conversation. Deploying to live uploads the strategy to MindStrat's cloud, the same as deploying from the app.

## Two things worth knowing before you trade on it

**Every cost default in the app is zero.** Commission and slippage default to 0 in every surface, so an unconfigured backtest prices a frictionless market and every strategy looks better than it is. Set them to the rates your exchange actually charges before you believe a number (for reference, 0.05% per side was Binance's standard futures taker fee when this was written; check your own account).

**A strategy that exits on take-profit or stop-loss needs intrabar simulation.** Without it, when one candle touches both levels the engine has to assume which came first, and it assumes the stop. Turning intrabar on can change a result substantially in either direction.

Both are explained in `mindstrat://settings`. The assistant is told to read it.

---

## Troubleshooting

**`BACKEND_UNREACHABLE`**: the app is not running. Start MindStrat and try again. Ask your assistant to run `backend_status` to confirm.

**`401` / `local.no_session`**: the app is running but you are signed out, or it restarted and lost the session. Sign in, or just click the MindStrat window to bring it into focus.

**`spawn uvx ENOENT`**: your assistant cannot find `uvx`. Install uv (above) and open a new terminal. If it persists, use the full path: run `where uvx` and put that path in the command instead of `uvx`.

**It connected but the tools do nothing**: in Claude Code, check you registered with `--scope user`. Without it the server only exists in one directory.

---

## More

- [MindStrat MCP server: setup for each assistant](https://mindstrat.ai/features/mcp-server/)
- [The MSF strategy format](https://mindstrat.ai/features/strategy-format/)
- [Live trading in MindStrat](https://mindstrat.ai/features/live-trading/)
- [Plans and pricing](https://mindstrat.ai/pricing/)

---

## License

Licensed under the [Apache License, Version 2.0](https://github.com/MindStrat-AI/mindstrat-mcp/blob/main/LICENSE). See [NOTICE](https://github.com/MindStrat-AI/mindstrat-mcp/blob/main/NOTICE) for the copyright holder.

The license covers this server and its manual. It does not grant any right to use the MindStrat name or logo (section 6 of the license), and it does not cover the MindStrat app or the service it connects to, which are governed by their own terms.
