# MindStrat MCP: an MCP server for algorithmic crypto trading

<!-- mcp-name: io.github.MindStrat-AI/mindstrat-mcp -->

[![PyPI](https://img.shields.io/pypi/v/mindstrat-mcp)](https://pypi.org/project/mindstrat-mcp/)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.MindStrat--AI%2Fmindstrat--mcp-blue)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.MindStrat-AI/mindstrat-mcp)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/MindStrat-AI/mindstrat-mcp/blob/main/LICENSE)
![Platform: Windows](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-lightgrey)

**Backtest, optimize, validate and live-trade crypto strategies from your AI assistant, in one conversation.**

**MindStrat MCP** is a local MCP server that connects AI assistants such as Claude Code, Codex or Gemini CLI to [MindStrat](https://mindstrat.ai), a Windows desktop app for algorithmic crypto trading. Your assistant downloads market data, writes strategies in Python and backtests them with real costs, optimizes their parameters, tests them for overfitting with walk-forward and Monte Carlo, and deploys them to demo (paper trading on live prices) or live trading, starting with Binance.

Describe what you want in plain language. Everything the assistant does shows up on the same screens you use, and nothing goes live until you decide. The logic and the risk stay yours.

It is a standard MCP server that runs locally, so it works with any assistant that supports MCP and can run local servers: Claude Code, Claude Desktop, Codex, Grok Build, Gemini CLI, GitHub Copilot and more. Setup for each is below.

[Install](#install) · [What it can do](#what-your-assistant-can-do) · [Key features](#key-features) · [How it compares](#how-it-compares) · [Safety](#you-stay-in-control) · [FAQ](#faq) · [All 62 tools](#all-62-tools)

> Your assistant brings the reasoning. The app does the work — on your PC, where you can watch it.

## At a glance

| | |
|---|---|
| **What it is** | A local MCP server (stdio) for algorithmic crypto trading, connected to the MindStrat desktop app |
| **What it covers** | Market data, strategy writing in Python, backtests with costs, parameter optimization, robustness tests, portfolios, demo and live trading |
| **Robustness tests** | Hold-Out Validation, Rolling Walk-Forward, Trade Monte Carlo, Market Monte Carlo and Intrabar Simulation |
| **Size** | 62 tools and 9 resources: MindStrat's manual, built in |
| **Markets** | Crypto, starting with Binance: Spot and USDⓈ-M futures, 14 timeframes from 1 minute to 1 month |
| **Assistants** | Claude Code, Claude Desktop, Codex, Grok Build, Gemini CLI, GitHub Copilot in VS Code and other MCP clients that run local servers |
| **Requires** | The MindStrat app on Windows 10 or 11, running and signed in, and [uv](https://docs.astral.sh/uv/) |
| **Live trading** | Off by default. Once you enable it, every action still needs its own confirmation |
| **Price** | Included in every MindStrat plan, from $19/month. Try Pro free for 30 days, then $49/month unless you cancel (monthly billing only) |
| **Install** | `uvx mindstrat-mcp@latest`, from [PyPI](https://pypi.org/project/mindstrat-mcp/). In the official MCP Registry as `io.github.MindStrat-AI/mindstrat-mcp` |
| **License** | Apache-2.0, for this server and its manual |

## Who it's for

- **Traders with ideas, not code.** Describe a strategy in plain language. Your assistant writes it in Python, backtests it at your exchange's fees and shows you the code and the results in the app.
- **Systematic and quant traders.** Put robustness testing inside the loop: hold-out on data the parameters never saw, rolling walk-forward, Monte Carlo on the trades and on the market, and intrabar simulation, to expose overfitting before a strategy trades real money.
- **Developers who work with AI agents.** One server covers the loop from research to execution, and the code you backtest is the code that runs live.

---

## What your assistant can do

In a conversation, your assistant can do almost everything you do with the mouse, across every section of the app.

| Section | What the assistant does |
|---|---|
| **Market Assets** | Sees which data you have and its quality: missing candles, duplicates, date range. Downloads OHLCV candle history for Binance Spot and USDⓈ-M futures in 14 timeframes, from 1 minute to 1 month, extends it to the latest candle and repairs gaps. |
| **Strategy Creator** | Writes the strategy in [MSF, MindStrat's strategy format](https://mindstrat.ai/features/strategy-format/), and loads it into your editor, where you see it. Backtests it with commission and slippage, adjusts parameters, runs it again and saves it to your library. Reads every trade and every fill: pyramids, partial closes, commission paid. |
| **Python analysis** | Runs its own analysis on your local data with pandas and pandas-ta, in an isolated kernel. |
| **Strategy Optimizer** | Builds the configuration from a saved strategy and tells you how many combinations it has. Sets the search method (Random, Brute Force, Sequential MC or Sequential Jump), objective, parameter ranges, number of cycles, walk-forward (Hold-Out or rolling), Trade Monte Carlo, Market Monte Carlo and Intrabar. Starts, pauses, resumes and stops runs, and scales from 1 to 64 workers with a RAM cap. |
| **Validation** | Re-tests a strategy on data it never saw. Runs the finalist validation battery on a saved strategy exactly as it is (rolling walk-forward, the harsh Trade Monte Carlo modes and Intrabar), and the Market Monte Carlo. |
| **Strategy Manager** | Lists and filters strategies by metrics and robustness. Opens the detail: net profit, ROI, profit factor, drawdown, Sharpe, Sortino, win rate, commission paid, and largest win and loss. Walks through an optimization's cycles with their Hold-Out and Monte Carlo results, promotes a cycle to a strategy, renames, marks favorites and deletes. |
| **Portfolios** | Builds portfolios from saved strategies and reads the combined book: metrics and each strategy's contribution. |
| **Live trading** | Lists what's running in the cloud with its status, P&L, trades, events and last error. Deploys to demo or live on your exchange account, stops, changes order size and adds or withdraws capital. Every one of those actions is off by default. |

**62 tools**, grouped by the screen they drive ([full list](#all-62-tools)). They call the same endpoints the app's own screens call, so the app owns every result. Nothing here recomputes a metric.

## Key features

| Feature | What it gives you | Plans |
|---|---|---|
| **Any logic, in Python** | Strategies are Python code in the MSF format: your own indicators, entries and exits, position sizing, pyramiding, partial take-profits and trailing stops. Any idea you can write as rules can be built, not only preset blocks. | All |
| **Multi-timeframe and multi-symbol** | A strategy can read up to three extra datasets from the same market, such as a higher timeframe or another symbol. | All |
| **Backtests with real costs** | Percentage or fixed commission, fixed or volume-based slippage, set on every run. | All |
| **Strategy Optimizer** | Four search methods, no cap on optimization cycles, and 1 to 64 parallel workers on your own PC. | All |
| **Intrabar Simulation** | Stops and targets filled in the order they really hit. | All |
| **Hold-Out Validation** | Parameters re-tested on data they never saw. | All |
| **Rolling Walk-Forward** | The same out-of-sample test, repeated window after window across the history. | Pro, Elite |
| **Trade Monte Carlo** | Eight ways to stress the trade list: reorder it, resample it, keep a single stretch, drop a share of the trades, drop the best ones, drop a cluster, add noise and take a cut off every result. | Pro, Elite |
| **Market Monte Carlo** | Re-runs the strategy on hundreds to thousands of altered price histories, including stress scenarios anchored on real crashes, and answers three questions separately: does it hold on similar histories, does it survive the worst, is there an edge or is it luck. | Pro, Elite |
| **Live-Readiness Audit** | Before you deploy, the assistant checks the code against the rules that keep live trading in line with the backtest. | All |
| **Backtest-to-live parity** | The same strategy code runs in the backtest and in live. Nothing is rewritten to go live. | All |
| **24/7 cloud trading** | Strategies run in isolated cloud containers that keep trading with the app closed, in demo on live prices or live on your exchange account, with an email for every order and a safe mode that keeps stops working if something fails. Starter runs 2 strategies at once, Pro 6 and Elite 15. | All |

## From idea to live, in one place

1. **Data.** "Download ETHUSDT futures 1h history and check it for gaps."
2. **Strategy.** The assistant writes it in MSF and the code appears in your editor.
3. **Backtest.** Run at the commission you ask for, with every trade and fill readable.
4. **Optimization.** It sets up the run and waits for your OK before pressing Start, the same button you would.
5. **Validation.** Out-of-sample Hold-Out, rolling walk-forward, Monte Carlo on the trades and on the market, and Intrabar simulation.
6. **Portfolio.** Combine saved strategies and see what each one contributes.
7. **Deploy.** The same strategy goes to demo (paper trading on live prices) or live, with explicit confirmation, and runs 24/7 in the cloud.

The whole flow runs inside the app you already use. You chain whatever you need in plain language, on a strategy with any logic.

## How it compares

Many trading MCP servers specialize in one stage of the work. Exchange servers read balances and place orders. Market-data servers serve prices and indicators. Backtesting servers run a test on code you bring.

MindStrat MCP is built around the whole loop instead:

- **Research to execution in one place.** Data, strategy writing, backtests with costs, optimization, five robustness tests, portfolios and demo or live deployment, in the same app.
- **Same code, backtest to live.** The code that passed the tests is the code that trades live, so the backtest and the live strategy can't drift apart through a rewrite.
- **Results you can check.** Every number comes from the app, and every step is on your screen.

If all you need is to place orders on an exchange from a chat, an exchange MCP server is simpler.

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

1. **The MindStrat desktop app** (Windows), installed, **running** and signed in. This server talks to the app's local backend; it does nothing on its own. The MCP server is included in every plan; you can try Pro free for 30 days, then $49/month unless you cancel (monthly billing only) ([plans](https://mindstrat.ai/pricing/)).
2. **[uv](https://docs.astral.sh/uv/getting-started/installation/)**, which runs the server.
3. **An AI assistant that runs local MCP servers.**

It is a one-time setup. Pick your assistant:

**Claude Code**

```bash
claude mcp add mindstrat --scope user -- uvx mindstrat-mcp@latest
```

Restart Claude Code and check it connected with `/mcp`. `--scope user` makes it available in every directory; without it Claude Code registers the server only for the folder you happened to be in.

**Codex**

```bash
codex mcp add mindstrat -- uvx mindstrat-mcp@latest
```

Check it with `/mcp`.

**Grok Build** (terminal)

```bash
grok mcp add mindstrat -- uvx mindstrat-mcp@latest
```

Check it with `/mcps`.

**Any other MCP client** — Claude Desktop, the Grok Build desktop app (formerly Cursor), Gemini CLI and others. Add this to the client's MCP configuration and restart it:

```json
{
  "mcpServers": {
    "mindstrat": {
      "command": "uvx",
      "args": ["mindstrat-mcp@latest"]
    }
  }
}
```

In Claude Desktop the file is under Settings → Developer → Edit Config; in the Grok Build desktop app, `~/.cursor/mcp.json`; in Gemini CLI, `~/.gemini/settings.json`. If your client asks for a command instead of a config file (GitHub Copilot in VS Code, for example), add a command (stdio) server with `uvx mindstrat-mcp@latest`.

### Don't have uv?

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new terminal afterwards so it lands on your PATH.

### Good to know

- The app has to be open. The server doesn't work on its own or in the cloud.
- It keeps itself up to date: with `@latest`, each start picks up the newest release. Leave it in the command.
- Market data and live trading start with Binance: Spot and USDⓈ-M futures. Binance is the first supported exchange; more are planned.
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

> Run the Market Monte Carlo on strategy 47 with a 25% drawdown limit, and tell me which of the three questions it fails, if any.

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

## FAQ

### What is the MindStrat MCP server?

A local MCP server for algorithmic crypto trading. It gives your AI assistant access to MindStrat, a Windows desktop app for crypto trading strategies. Through 62 tools, the assistant downloads market data, writes and backtests strategies, optimizes and validates them, builds portfolios and manages live trading, using the same actions as the app's own screens.

### Can I backtest crypto trading strategies with Claude, Codex or another AI assistant?

Yes, with this server. Your assistant downloads Binance Spot or USDⓈ-M futures candles, writes the strategy in Python and runs the backtest in MindStrat with the commission and slippage you set. It reads back every trade and fill and the run's metrics (ROI, profit factor, drawdown, Sharpe, Sortino, win rate), and it can then optimize the parameters and run robustness tests on the result.

### Does it support paper trading?

Yes. Demo runs the strategy 24/7 in the cloud on live exchange prices and simulates the fills: no orders are sent and no real money is used. Going live uses the same code; only the environment and the exchange account change. From the assistant, deploying to demo counts as a live action too, so it stays off until you enable live actions.

### Can it detect overfitting?

It runs the tests built to expose it. Hold-Out Validation re-tests the parameters on data they never saw, and Rolling Walk-Forward repeats that window after window. Trade Monte Carlo stresses the trade list. Market Monte Carlo re-runs the strategy on altered price histories and checks for luck with a market permutation test and a deflated Sharpe ratio. No test proves a strategy will keep working; these show you which ones did not hold up. Hold-Out is in every plan; the other three are in Pro and Elite.

### Do I need to know how to code?

No. Describe the strategy in plain language and your assistant writes it in Python, in the MSF format, and loads it into your editor, where you can read and change it. If you do write Python, you can bring your own logic.

### Which AI assistants work with it?

Any assistant that runs local MCP servers: Claude Code, Claude Desktop, Codex, Grok Build, Gemini CLI, GitHub Copilot in VS Code and others. Browser and phone chats can't connect, because they can't reach the app on your PC.

### Does it need the MindStrat app?

Yes. The app has to be installed on Windows, running and signed in. The server talks to the app's local backend and does nothing on its own.

### Does it work on macOS or Linux?

No. The server needs the MindStrat app running on the same computer, and the app runs on Windows 10 and 11.

### Can the AI trade real money?

Only if you allow it. Deploying, stopping and resizing live strategies, and moving their capital, stay off until you set `MINDSTRAT_MCP_ALLOW_LIVE=1`, and even then every action needs its own confirmation. In demo, fills are simulated on live exchange prices and no order is sent.

### Can strategies run 24/7?

Yes. Deployed strategies, demo or live, run in isolated cloud containers that keep trading with the app closed. Starter runs 2 strategies at once, Pro 6 and Elite 15. You get an email for every order, and a strategy that hits an error goes into safe mode: its take-profits and stops keep working and new entries are blocked.

### Which exchanges and markets does it support?

Today, Binance: Spot and USDⓈ-M futures, for market data and live trading. Binance is the first supported exchange, not the only one planned: support for more exchanges is on the way.

### How much does it cost?

The MCP server is included in every MindStrat plan: Starter ($19/month), Pro ($49/month) and Elite ($149/month). Try Pro free for 30 days, then $49/month unless you cancel (monthly billing only). Your AI assistant comes from your AI provider, under your own account with them. See the [plans](https://mindstrat.ai/pricing/).

### Can the assistant see my exchange API keys?

No. Keys are added only in the app. The assistant can list your exchange accounts with the keys masked, but it can never create or delete them.

---

## All 62 tools

<details>
<summary>Show the full list, grouped by the screen each tool drives</summary>

**System (1)**

- `backend_status`: checks that the app is running and reachable.

**Market Assets (7)**

- `assets_overview`: exchange environments, tradable symbols and storage used.
- `list_datasets`: downloaded datasets with rows, date coverage and size.
- `start_download`: queues a candle history download.
- `get_download_jobs`: download progress and results.
- `cancel_download`: cancels a queued or running download.
- `maintain_dataset`: extends a dataset to the latest candle, or repairs its gaps.
- `delete_dataset`: deletes a dataset (asks for confirmation).

**Strategy Creator and backtests (17)**

- `lookup_indicator`: an indicator's signature, and which library must implement it so live matches the backtest.
- `editor_load_code`: loads strategy code into your editor (asks for confirmation).
- `editor_run_backtest`: backtests what is in the editor.
- `editor_set_parameters`: changes the strategy's parameter values.
- `editor_save_to_library`: saves the strategy with the trades and metrics of its last run.
- `list_saved_strategies`: your strategy library.
- `get_saved_strategy`: one saved strategy, with its code on request.
- `list_backtest_datasets`: the datasets available for backtests.
- `get_dataset_summary`: coverage and data quality for one dataset.
- `get_intrabar_timeframes`: the finer timeframes intrabar simulation can use.
- `get_price_window`: a window of OHLCV candles, up to 500 bars.
- `list_backtests`: stored backtests with headline metrics.
- `get_backtest`: one backtest's metrics.
- `get_backtest_trades`: closed trades, paged, with a summary.
- `get_backtest_orders`: every fill behind those trades: pyramids, partial closes, commission paid.
- `run_backtest`: backtests a saved strategy or any code without touching your editor.
- `run_python`: Python analysis on your local data, with pandas and pandas-ta, in an isolated kernel.

**Strategy Manager and portfolios (17)**

- `list_manager_strategies`: saved strategies, filtered by metrics and robustness.
- `get_strategy_detail`: one strategy's metrics, extended metrics, robustness and costs.
- `get_strategy_orders`: one strategy's fills, filtered.
- `list_metric_filters`: the metrics you can filter by.
- `list_optimizations`: optimization runs.
- `get_optimization_summary`: one run's summary and totals.
- `list_optimization_cycles`: a run's cycles with their metrics, Hold-Out and Monte Carlo results.
- `get_cycle_robustness`: one cycle's Hold-Out and Monte Carlo evidence.
- `get_cycle_detail`: one cycle in full.
- `update_strategy_meta`: renames, describes or marks a strategy as favorite.
- `save_cycle_as_strategy`: promotes a cycle to a saved strategy.
- `create_strategy_from_rolling`: creates a strategy from a rolling walk-forward run.
- `list_portfolios`: portfolios with their summaries.
- `get_portfolio`: a portfolio's combined metrics and each strategy's contribution.
- `manage_portfolio`: creates, updates or deletes a portfolio (deleting asks for confirmation).
- `delete_manager_items`: deletes a strategy or an optimization (asks for confirmation).
- `get_manager_job_status`: progress of save and delete jobs.

**Optimizer and validation (11)**

- `prepare_optimization`: builds a runnable configuration from a saved strategy and counts the combinations.
- `configure_optimization`: fills in the Optimizer: method, objective, ranges, cycles and robustness tests. Starts nothing.
- `start_optimization`: presses Start on the Optimizer.
- `get_optimization_status`: a run's progress and best result.
- `control_optimization`: pauses, resumes or stops a run, or changes its workers.
- `get_optimizer_capacity`: RAM and workers, to size a run.
- `validate_finalist`: the finalist battery on a saved strategy: rolling walk-forward, the harsh Trade Monte Carlo modes and Intrabar.
- `attach_rolling_to_strategy`: attaches rolling walk-forward results to their strategy.
- `get_price_paths_catalog`: the Market Monte Carlo's settings, stress presets and the real crashes they are anchored on.
- `validate_price_paths`: checks a Market Monte Carlo configuration before it runs.
- `get_price_paths_result`: the Market Monte Carlo verdict: similar histories, stress and luck.

**Live trading (9)**: the last five are off by default.

- `live_auth_status`: whether the app is signed in and live actions are enabled.
- `list_live_strategies`: running strategies with status, P&L and last error.
- `get_live_strategy`: one strategy's summary, trades, events or configuration.
- `list_exchange_accounts`: connected exchange accounts, with keys masked.
- `deploy_live_strategy`: deploys a saved strategy to demo or live.
- `stop_live_strategy`: stops a strategy. Open positions stay open.
- `update_live_order_size`: changes a running strategy's order size.
- `deposit_live_capital`: adds capital to a running strategy.
- `withdraw_live_capital`: takes capital out of a running strategy.

</details>

---

## Risk notice

MindStrat and this server are software for researching, testing and running your own trading strategies. They are not financial advice, and nothing here recommends a trade. Backtests and robustness tests measure how a strategy behaved on past data; none of them guarantees future results. Crypto trading, and futures trading in particular, can lose money quickly. What you deploy, and with how much, is your decision.

## More

- [MindStrat MCP server: setup for each assistant](https://mindstrat.ai/features/mcp-server/)
- [Strategy Optimizer](https://mindstrat.ai/features/strategy-optimizer/)
- [Robustness testing: hold-out, walk-forward, Monte Carlo and intrabar](https://mindstrat.ai/features/robustness-testing/)
- [The MSF strategy format](https://mindstrat.ai/features/strategy-format/)
- [Live trading in MindStrat](https://mindstrat.ai/features/live-trading/)
- [How to backtest a crypto trading strategy](https://mindstrat.ai/guides/backtest-crypto-trading-strategy/)
- [Plans and pricing](https://mindstrat.ai/pricing/)

<a href="https://glama.ai/mcp/servers/MindStrat-AI/mindstrat-mcp">
  <img width="380" height="200" src="https://glama.ai/mcp/servers/MindStrat-AI/mindstrat-mcp/badge" alt="MindStrat MCP server on Glama" />
</a>

---

## License

Licensed under the [Apache License, Version 2.0](https://github.com/MindStrat-AI/mindstrat-mcp/blob/main/LICENSE). See [NOTICE](https://github.com/MindStrat-AI/mindstrat-mcp/blob/main/NOTICE) for the copyright holder.

The license covers this server and its manual. It does not grant any right to use the MindStrat name or logo (section 6 of the license), and it does not cover the MindStrat app or the service it connects to, which are governed by their own terms.
