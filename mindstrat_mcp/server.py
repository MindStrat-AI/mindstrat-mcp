"""MindStrat MCP server (stdio transport).

Exposes the local MindStrat backend as MCP tools so an agent can drive the
desktop app while it is running. This is the only module that imports the MCP
SDK; tool implementations live in ``mindstrat_mcp/tools/`` as plain async
functions taking a BackendClient.

Entry point: the ``mindstrat-mcp`` console script (see pyproject.toml).
Registered with: claude mcp add mindstrat -- uvx --from git+<repo> mindstrat-mcp
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from typing import Annotated, Literal  # noqa: E402

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402
from pydantic import Field  # noqa: E402

from mindstrat_mcp import __version__, config  # noqa: E402
from mindstrat_mcp.client import BackendClient  # noqa: E402
from mindstrat_mcp.tools import assets as assets_tools  # noqa: E402
from mindstrat_mcp.tools import creator as creator_tools  # noqa: E402
from mindstrat_mcp.tools import knowledge as knowledge_tools  # noqa: E402
from mindstrat_mcp.tools import live as live_tools  # noqa: E402
from mindstrat_mcp.tools import manager as manager_tools  # noqa: E402
from mindstrat_mcp.tools import optimizer as optimizer_tools  # noqa: E402
from mindstrat_mcp.tools import price_paths as price_paths_tools  # noqa: E402
from mindstrat_mcp.tools import system as system_tools  # noqa: E402


def _configure_logging() -> None:
    """Log to stderr and a rotating file. Never stdout: it carries the protocol."""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    try:
        log_path = config.mcp_state_dir() / "mcp.log"
        handlers.append(
            RotatingFileHandler(
                log_path, maxBytes=2_000_000, backupCount=2, encoding="utf-8"
            )
        )
    except OSError:
        pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


_configure_logging()
logger = logging.getLogger("mindstrat.mcp")


def _hints(*, read_only: bool, destructive: bool, idempotent: bool, open_world: bool) -> ToolAnnotations:
    """All four MCP hints, always. A hint left out reads as its protocol default,
    which for any tool that writes is "destructive" whether it is or not."""
    return ToolAnnotations(
        read_only_hint=read_only,
        destructive_hint=destructive,
        idempotent_hint=idempotent,
        open_world_hint=open_world,
    )


# Reads served by the app on this PC.
READ_ONLY = _hints(read_only=True, destructive=False, idempotent=True, open_world=False)
# Reads the app answers by asking MindStrat's cloud (live trading lives there).
READ_ONLY_CLOUD = _hints(read_only=True, destructive=False, idempotent=True, open_world=True)

# Parameters several tools share, described once so they read the same everywhere.
Confirm = Annotated[
    bool,
    Field(description="Must be true to proceed. Without it the tool refuses and changes nothing."),
]
OptId = Annotated[
    int, Field(description="Optimization run id (opt_id), as list_optimizations returns it.")
]
Cycle = Annotated[
    int, Field(description="Cycle number within that run, as list_optimization_cycles returns it.")
]
SavedStrategyId = Annotated[
    int,
    Field(
        description=(
            "Saved strategy id, as list_manager_strategies, list_saved_strategies or "
            "editor_save_to_library return it."
        )
    ),
]
DatasetId = Annotated[
    str,
    Field(
        description=(
            "Dataset id (the snapshot id of downloaded candles), as list_backtest_datasets "
            "or list_datasets return it."
        )
    ),
]
LiveStrategyId = Annotated[
    str,
    Field(
        description=(
            "Live strategy id, as list_live_strategies returns it. Not the saved strategy id."
        )
    ),
]
IncludeCode = Annotated[
    bool,
    Field(description="Also return the strategy's Python source. Off by default: it can be long."),
]

INSTRUCTIONS = """\
MindStrat is the user's desktop trading app: market data, strategy creation and
backtests, parameter optimization with robustness tests, a strategy library, and
live trading. Its six sections, the vocabulary of objects and the shape of every
identifier are in `mindstrat://product-map` — read it first if you do not
already know the app. The app must be running for any tool to work; start with
`backend_status` when anything fails to connect, and note the user must also be
signed in, since a `401 local.no_session` means they are signed out and there is
nothing you can do about it but ask.

You are operating the user's own app, not a copy of it. These tools call the
same endpoints its screens call, in the same order, and the app owns every
result: never recompute a metric, a robustness score or a backtest from a trade
list. Win rate is on a 0-100 scale.

Three pieces of state are global to the app and shared with whatever the user
has on screen:

- The **Code Creator** session is the one they have open. `editor_load_code`
  replaces what is loaded there, including unsaved work, which is why it needs
  `confirm=true`. The loop is load -> `editor_run_backtest` ->
  `editor_set_parameters` -> run again -> `editor_save_to_library` once it
  holds up.
- **The last backtest** is a single slot. Every run overwrites it, including
  `run_backtest`, which also loads the code it ran into the Code Creator, and it
  is what the user's own Save button reads from. If they have unsaved work, say
  so first.
- **The Optimizer configuration** is one stored form. `configure_optimization`
  overwrites it wholesale rather than merging, so anything you do not set is
  inherited from whatever they left there. It saves the configuration and starts
  nothing; `start_optimization` validates it and starts the job, and neither
  needs the screen open.

Before configuring a backtest or an optimization, read `mindstrat://settings`.
The one thing to carry without looking it up: **every cost default in this app
is commission 0 and slippage 0**, loading a strategy resets it, and nothing
carries your cost configuration from one call to the next — so pass `capital_cfg`
explicitly every time, or the numbers you get are frictionless and meaningless.
Three more from that document, because each fails silently: a `method` the
engine does not know falls back to Random; a parameter range is expanded from
the TYPE of its `default`, so an integer default searches whole numbers however
fine the step, and a range reaching 0 on a stop-loss means no stop at all; and
`sqn` is offered as an objective in the rolling dialog but does not exist in the
engine, which makes every candidate score 0 and leaves the first cycle as the
permanent "best". Use `profit`, `winrate` or `sharpe`.

Writing a strategy is governed by the MSF format, version 1.1, and by one rule
above all others: the same `trading_strategy()` runs in the backtest and in
live, and in both it runs many times — at each bar's start, when an order of
the book fires, after every result, when an auxiliary candle closes — so its
result must not depend on how many times it runs. Code that behaves
differently across the two engines is a bug, not a tradeoff. Read
`mindstrat://msf/parity` before writing any. The non-negotiables:

- **Declare `msf_version = "1.1"`**, and make `engine.on_bar(bar=..., time=...)`
  the first, unconditional statement of a `for` loop over the rows: that is
  the loop the backtest re-runs where live runs.
- **Never read the current bar's `h[i]`, `l[i]` or `c[i]` for a decision, a
  level or an exit.** In backtest that is the future; in live it is the forming
  bar. Decisions read the closed bar `[i-1]`.
- **Whatever happens when the price reaches a level goes in the order book** —
  `engine.close(tp=…, sl=…, trailing=…, size_pct=…, lot=…)`,
  `engine.buy/sell(when=engine.above(x) | engine.below(x))`, `engine.modify`,
  `engine.set_exit` — asked on every run, after the entry, with constant
  `signal` strings. It is the only channel with intra-bar precision; a partial
  or an entry decided by hand on `h[i-1]` acts a bar late. Not asking for an
  order again does not remove it: cancel one whose condition no longer applies
  (the opposite entry trigger once a position opens).
- **Re-entering inside a bar is the exception.** An entry trigger without
  `rearm` fires once per bar per `signal`: after a stop it re-enters on the
  next bar; a second entry on the same bar takes another `signal`.
  `rearm=True` is where live can do more than the backtest (it sees every tick
  of a whipsaw): only when the logic needs it (a grid), and always with
  `engine.max_intraday_filled_orders(int(params["max_daily_orders"]))` called
  once before the loop — a safety brake sized well above the backtest's
  busiest day, checked after the backtest with `get_backtest_orders`, and kept
  fixed in the Optimizer (`mindstrat://msf/canon` §6.3, §6.12).
- **Trading facts come from `engine.entries` and `engine.orders`; strategy
  state lives in `engine.persist`**, never in a Python local (locals reset on
  every run). Guard each accumulation with a `last_t` timestamp, never an index.
- **The capital is read from the engine, never kept by the strategy:**
  `engine.equity`, `engine.available` (what is left to buy; use
  `max(0, engine.available)` only when the strategy needs a budget) and
  `engine.capital_moves`. Periodic deposits go through `engine.deposit`, guarded
  once per date against `capital_moves` (`mindstrat://msf/canon` §9, library
  Example 7). The capital is virtual: never tell the user to fund the exchange.
- **Path-dependent indicators never receive the forming bar**: feed to
  `n_closed = n - 1`, pad the output with a trailing `None`, decide on `[i-1]`.
- **Convergent indicators go through pandas-ta** into a local numpy array;
  **path-dependent ones through talipp + `engine.persist`**. Implementing a
  path-dependent indicator with pandas-ta (`ta.supertrend`, `ta.obv`, `ta.psar`,
  `ta.vwap`) passes the backtest and silently breaks in live. The native
  indicator catalog in `mindstrat://msf/parity` is binding; call
  `lookup_indicator` rather than deciding a library or a signature from memory.
- **Auxiliaries are aligned by their candles' close time**, never their open
  time (look-ahead); `data_aux` holds only closed candles.
- **Never mutate `data`** (`data["col"] = ...` is rejected — the optimizer
  shares one DataFrame across trials), and never read the clock or use
  randomness (rejected too).
- **`engine.get_trades()` is never for a decision** — in live it holds only the
  current run's trades. Read `engine.entries`, or
  `engine.custom.get("consecutive_losses", 0)`.
- **`warmup_spec` is live-only metadata.** The backtest ignores it and passes
  the whole dataset, so a wrong or incomplete spec is invisible until deploy.
  Size it by asking, for every indicator and look-back, how long the
  computation remembers old bars — from how it is computed, not from its name,
  so it holds for the user's own indicators too (canon §1.6). Declare
  `"epsilon": 1e-8` in it and in each auxiliary entry, and give every
  look-back written as a number (`c[i-3]`) its own parameter in
  `simple_windows`.
- **The chart draws what the decisions read** (`mindstrat://msf/visualization`):
  everything measured in price on the candles — volatility as the stop or the
  channel, never the raw ATR; an oscillator's threshold as the price that
  reaches it; the stop, the take-profit and an entry trigger only while they
  exist (NaN breaks the line). Only a value with no price equivalent (ADX, a
  MACD histogram, volume) gets its own pane. Colors only from the palette there.
  The user validates a strategy on this chart before any metric: every entry
  right after the candle that crossed its line, every exit on its line.

The code validator rejects talipp built at module level, writes into `data`,
the clock, randomness and more than three auxiliaries — nothing else. The
Live-Readiness Audit in `mindstrat://msf/parity` is the rest of the safety net,
so run it after every backtest and enumerate every indicator and every order by
name rather than judging from impression.

Live trading acts as the user signed in to the app; this server holds no
credentials of its own. Deploying, stopping and resizing need
`MINDSTRAT_MCP_ALLOW_LIVE=1` and `confirm=true`, and `environment="live"`
trades real money. Stopping a live strategy tells it to stop deciding: it does
not close an open position, so never report a stop as a position closed.
"""

mcp = MCPServer(
    name="mindstrat",
    instructions=INSTRUCTIONS,
    version=__version__,
)

client = BackendClient()

# The manual. Read on demand rather than carried in every conversation, and
# shipped with the server so it works on a machine that has the app but not this
# repo — which is the whole point of distributing it.
_MANUAL = knowledge_tools.MANUAL_DIR
# Everything served lives in the manual now, including the tool catalogue.
_DOCS = _MANUAL


def _read_doc(path: Path) -> str:
    """Read a reference document, failing loudly when it has moved.

    A resource that quietly returns nothing is worse than one that errors: the
    model would carry on writing strategies without the rules it was supposed to
    have read.
    """
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"Reference document missing: {path}") from exc


@mcp.resource(
    "mindstrat://product-map",
    name="The MindStrat product map",
    description=(
        "What the app is and what each of its six sections does — Market "
        "Assets, Strategy Creator, Optimizer, Strategy Manager, Portfolios, "
        "Live Trading — plus the vocabulary of objects and the exact shape of "
        "each identifier (a snapshot id is not a strategy id), which state you "
        "share with the user at the screen, which resources there is exactly "
        "one of, and what is lost when the app restarts. Read this first when "
        "you do not already know the app."
    ),
    mime_type="text/markdown",
)
def product_map() -> str:
    return _read_doc(_MANUAL / "product_map.md")


@mcp.resource(
    "mindstrat://settings",
    name="Settings — units, defaults, and the ones that lie",
    description=(
        "Every control that changes a result: the cost model and why every "
        "default in the app is commission 0 and slippage 0, the units that "
        "differ by 100x between adjacent fields, the optimizer's search "
        "methods and its two objective metrics that actually work, how a "
        "parameter range is expanded from the TYPE of its default, what each "
        "robustness test configures, where 0 means 'off' rather than zero, and "
        "which invalid values are silently replaced instead of refused. Read "
        "before configuring a backtest or an optimization."
    ),
    mime_type="text/markdown",
)
def settings_guide() -> str:
    return _read_doc(_MANUAL / "settings.md")


@mcp.resource(
    "mindstrat://msf/parity",
    name="Writing a strategy that behaves the same live as in the backtest",
    description=(
        "The rule the MSF format exists to protect: the same function runs "
        "many times in both engines — at bar starts, when a book order fires, "
        "after results and on auxiliary closes — so its result must not depend "
        "on how many times it runs. Covers what changed in MSF 1.1, the two "
        "execution channels (the order book and market orders), the ban on "
        "reading the current bar, facts from engine.entries versus state in "
        "engine.persist, order hygiene, the forming-bar quarantine, auxiliary "
        "alignment by close, the binding native indicator catalog (which "
        "library each indicator must use), the hard constraints, and the "
        "Live-Readiness Audit. Read before writing any strategy code."
    ),
    mime_type="text/markdown",
)
def parity_guide() -> str:
    return _read_doc(_MANUAL / "parity.md")


@mcp.resource(
    "mindstrat://msf/canon",
    name="MSF strategy canon",
    description=(
        "The binding definition of an MSF 1.1 strategy, opening with the API "
        "reference (§0, the contract: what is not there does not exist): "
        "module sections, the warmup spec, the signature; when the strategy "
        "runs in live and how the app's backtest reproduces it; engine.entries, "
        "persist, market orders and the order book (conditional close, trigger "
        "entries, modify, cancel, set_exit); the two-engine indicator system; "
        "auxiliaries and bar=; costs and equity; live-only behaviour; what "
        "still differs between backtest and live; and the old patterns to "
        "replace."
    ),
    mime_type="text/markdown",
)
def msf_canon() -> str:
    return _read_doc(_MANUAL / "msf_canon.md")


@mcp.resource(
    "mindstrat://msf/runtime-constraints",
    name="MSF runtime constraints",
    description=(
        "What the runtime rejects and what fails only in live: prohibited "
        "patterns (the clock and randomness included), structural limits, "
        "engine constraints and the EngineError cases of the order book, "
        "talipp constraints, optimizer-safe code, auxiliary datasets, the "
        "library decision rule, the commission model, and the forming-bar "
        "quarantine."
    ),
    mime_type="text/markdown",
)
def msf_runtime_constraints() -> str:
    return _read_doc(_MANUAL / "runtime_constraints.md")


@mcp.resource(
    "mindstrat://msf/template",
    name="MSF canonical template",
    description=(
        "The skeleton every MSF 1.1 strategy follows, annotated section by "
        "section: talipp fed closed bars, an auxiliary aligned by close, a "
        "guarded signal exit, and exits in the order book. Start here when "
        "writing code."
    ),
    mime_type="text/markdown",
)
def msf_template() -> str:
    return _read_doc(_MANUAL / "Code_Template.md")


@mcp.resource(
    "mindstrat://msf/examples",
    name="MSF gold-standard examples",
    description=(
        "Nine complete MSF 1.1 strategies, each run in live's test harness and "
        "in the app's backtest: scaled take-profits with a break-even; DCA "
        "with a take-profit per lot; breakout triggers with a stop and a "
        "trailing; a decision on a faster auxiliary's bar (bar=); a pyramid "
        "and a partial with talipp SuperTrend; the DIY persist recipe for "
        "path-dependent indicators talipp lacks (Heikin-Ashi); DCA with a "
        "budget calendar; an ATR trailing inside a session window; and a grid "
        "that re-arms itself."
    ),
    mime_type="text/markdown",
)
def msf_examples() -> str:
    return _read_doc(_MANUAL / "strategy_library.md")


@mcp.resource(
    "mindstrat://msf/visualization",
    name="MSF chart series format",
    description=(
        "How a strategy draws its chart: what goes on the candles (everything "
        "in price, volatility and oscillator thresholds converted to price) and "
        "what in its own pane, lines drawn only while they matter (NaN breaks "
        "the line), the series types (line, histogram, area, fill), the palette "
        "by role, a complete example and the anti-patterns."
    ),
    mime_type="text/markdown",
)
def msf_visualization() -> str:
    return _read_doc(_MANUAL / "visualization_format.md")


@mcp.resource(
    "mindstrat://tools",
    name="Tool catalogue",
    description=(
        "Every tool grouped by the app screen it drives, which backend endpoint "
        "each one calls, and what is deliberately not exposed."
    ),
    mime_type="text/markdown",
)
def tool_catalogue() -> str:
    return _read_doc(_DOCS / "TOOLS.md")


@mcp.tool(
    name="backend_status",
    title="Check the connection to the MindStrat app",
    description=(
        "Check that the MindStrat desktop app's local backend is running and "
        "reachable, and report the port it was found on. Call it first whenever "
        "another tool fails to connect: it works whenever the app is open, signed "
        "in or not, and re-discovers the port each time; to check the sign-in "
        "itself use live_auth_status. Returns reachable, base_url, "
        "port, how the port was found, the backend's health and whether live "
        "actions are enabled on this server."
    ),
    annotations=READ_ONLY,
)
async def backend_status() -> dict:
    return await system_tools.backend_status(client)


# --------------------------------------------------------------------------
# Market Assets
# --------------------------------------------------------------------------

_TIMEFRAMES = "1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 1w or 1M"


@mcp.tool(
    name="list_datasets",
    title="List downloaded market datasets (Market Assets)",
    description=(
        "List the candle (OHLCV) datasets already downloaded in Market Assets: "
        "one row per dataset with its snapshot id, symbol, timeframe, market, "
        "date range (epoch seconds), rows, missing and duplicate bars, and size. "
        "Use it to see what data exists before downloading. To pick a backtest "
        "input with ISO dates use list_backtest_datasets; for one dataset's "
        "record use get_dataset_summary. Sorted by symbol, then timeframe."
    ),
    annotations=READ_ONLY,
)
async def list_datasets(
    symbol: Annotated[
        str | None, Field(description="Only symbols starting with this text, e.g. BTC or BTCUSDT.")
    ] = None,
    timeframe: Annotated[
        str | None, Field(description=f"Only this timeframe: {_TIMEFRAMES}.")
    ] = None,
    limit: Annotated[
        int | None,
        Field(description="Rows to return: 20 by default, 100 at most. Narrow with symbol or timeframe to see more."),
    ] = None,
) -> dict:
    return await assets_tools.list_datasets(client, symbol, timeframe, limit)


@mcp.tool(
    name="assets_overview",
    title="Market Assets overview: markets, symbols and storage",
    description=(
        "Describe what can be downloaded from an exchange: its markets, the "
        "symbols listed in one market, and the disk space all downloaded "
        "datasets use. Use it to find the exact symbol name before "
        "start_download; to see the datasets you already have, use "
        "list_datasets. Reads the app's own symbol catalogue, with no call to "
        "the exchange. Returns the markets, the matching symbols and the storage "
        "totals."
    ),
    annotations=READ_ONLY,
)
async def assets_overview(
    exchange: Annotated[
        str, Field(description="Exchange to describe. 'binance' is the one the app trades today.")
    ] = assets_tools.DEFAULT_EXCHANGE,
    environment: Annotated[
        str,
        Field(description="Market: 'spot' or 'futures_usd' (USDⓈ-M futures)."),
    ] = assets_tools.DEFAULT_ENVIRONMENT,
    symbol_filter: Annotated[
        str | None,
        Field(description="Only symbols containing this text, any case, e.g. 'eth'."),
    ] = None,
    symbol_limit: Annotated[
        int | None,
        Field(description="Symbols to list: 20 by default, 100 at most. symbol_count still counts all."),
    ] = None,
) -> dict:
    return await assets_tools.assets_overview(
        client, exchange, environment, symbol_filter, symbol_limit
    )


@mcp.tool(
    name="start_download",
    title="Download candle history (OHLCV) from the exchange",
    description=(
        "Queue a download of OHLCV candle history from the exchange into Market "
        "Assets and return the job. Use it for a symbol or timeframe you do not "
        "have yet; to extend or repair a dataset you already have, use "
        "maintain_dataset. It runs in the background inside the app: poll "
        "get_download_jobs until status is completed, which carries the new "
        "dataset's snapshot_id. Every call queues a new job, and jobs are held in "
        "memory, so an app restart drops them. Returns the job: id, status and "
        "progress."
    ),
    annotations=_hints(read_only=False, destructive=False, idempotent=False, open_world=True),
)
async def start_download(
    symbol: Annotated[str, Field(description="Exchange symbol, e.g. BTCUSDT.")],
    timeframe: Annotated[str, Field(description=f"Candle timeframe: {_TIMEFRAMES}.")],
    start: Annotated[
        int | None,
        Field(
            description=(
                "First candle, as a UNIX timestamp in MILLISECONDS. Omit to continue after "
                "the newest dataset of this symbol and timeframe, or from the first listed "
                "candle when there is none."
            )
        ),
    ] = None,
    end: Annotated[
        int | None,
        Field(description="Last candle, UNIX MILLISECONDS, after start. Omit to download up to now."),
    ] = None,
    exchange: Annotated[
        str, Field(description="Exchange: 'binance' is the one the app trades today.")
    ] = assets_tools.DEFAULT_EXCHANGE,
    environment: Annotated[
        str,
        Field(description="Market: 'spot' or 'futures_usd' (USDⓈ-M futures). COIN-M is not offered."),
    ] = assets_tools.DEFAULT_ENVIRONMENT,
    label: Annotated[
        str | None, Field(description="Optional free text stored on the job to tell it apart.")
    ] = None,
    max_retries: Annotated[
        int, Field(description="Times a failed job is re-queued before it fails, 0 to 5.")
    ] = 2,
) -> dict:
    return await assets_tools.start_download(
        client, symbol, timeframe, start, end, exchange, environment, label, max_retries
    )


@mcp.tool(
    name="get_download_jobs",
    title="Check the progress of candle downloads",
    description=(
        "Read candle download jobs: one job by job_id, or a list. Use it to poll "
        "a job from start_download or maintain_dataset until it is completed; "
        "a completed job carries the snapshot_id to use as dataset_id. Lists run "
        "oldest first. Jobs live in the app's memory, so one that vanishes after "
        "a restart was dropped, not finished. To stop a job, use "
        "cancel_download. Returns status, progress 0-100, bars downloaded and "
        "any error."
    ),
    annotations=READ_ONLY,
)
async def get_download_jobs(
    job_id: Annotated[
        str | None,
        Field(description="Job to read, as start_download or maintain_dataset returned it. Omit to list."),
    ] = None,
    status: Annotated[
        Literal["queued", "running", "completed", "failed", "cancelled"] | None,
        Field(description="When listing, only jobs in this status."),
    ] = None,
    limit: Annotated[
        int | None, Field(description="Jobs to list: 20 by default, 100 at most.")
    ] = None,
) -> dict:
    return await assets_tools.get_download_jobs(client, job_id, status, limit)


@mcp.tool(
    name="cancel_download",
    title="Cancel a queued or running candle download",
    description=(
        "Cancel a candle download job that is queued or running. Use it to stop "
        "a download started by mistake; to remove data already downloaded, use "
        "delete_dataset. The job is marked cancelled at once and a running "
        "download stops at its next progress step. A completed or failed job "
        "cannot be cancelled (409). To resume later, call start_download "
        "without start: it continues after the newest saved candle. Returns "
        "cancelled and job_id."
    ),
    annotations=_hints(read_only=False, destructive=False, idempotent=True, open_world=False),
)
async def cancel_download(
    job_id: Annotated[
        str, Field(description="Download job id, as start_download or maintain_dataset returned it.")
    ],
) -> dict:
    return await assets_tools.cancel_download(client, job_id)


@mcp.tool(
    name="maintain_dataset",
    title="Refresh a dataset to the latest candle or repair its gaps",
    description=(
        "Update a dataset you already have: 'refresh' extends it to the latest "
        "candle and 'repair_gaps' re-downloads missing bars. Use it when "
        "get_dataset_summary shows the range ends too early or missing is above "
        "0; for a new symbol or timeframe use start_download. Fetches from the "
        "exchange as a background job: poll get_download_jobs. Each call queues "
        "another job. A finished repair reports requested, repaired and "
        "structural gaps."
    ),
    annotations=_hints(read_only=False, destructive=False, idempotent=False, open_world=True),
)
async def maintain_dataset(
    snapshot_id: DatasetId,
    action: Annotated[
        Literal["refresh", "repair_gaps"],
        Field(description="'refresh' adds the newest candles; 'repair_gaps' refills missing ones."),
    ],
) -> dict:
    return await assets_tools.maintain_dataset(client, snapshot_id, action)


@mcp.tool(
    name="delete_dataset",
    title="Delete a downloaded dataset permanently",
    description=(
        "Permanently delete a downloaded dataset and its candles from this PC. "
        "Use it only to remove bad data or free space: it cannot be undone, and "
        "saved strategies, optimizations and portfolios built on it can no "
        "longer reload their data. To stop a download in progress, use "
        "cancel_download instead. Returns deleted and the snapshot_id."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def delete_dataset(snapshot_id: DatasetId, confirm: Confirm = False) -> dict:
    return await assets_tools.delete_dataset(client, snapshot_id, confirm)


# --------------------------------------------------------------------------
# Code Creator: strategies, datasets, backtests, Python kernel
# --------------------------------------------------------------------------


_CAPITAL_KEYS = (
    "{initial_capital, order_size_mode: 'fixed_value'|'fixed_qty'|'percent_of_equity', "
    "order_size (0-100 under percent_of_equity), commission (percent of notional per "
    "side: 0.05 = 0.05%), commission_type: 'percent'|'fixed', slippage_mode: "
    "'none'|'fixed'|'volume', slippage_bps (basis points, only with 'fixed'), "
    "slippage_k, risk_free_rate (annual %)}"
)


@mcp.tool(
    name="lookup_indicator",
    title="Look up an indicator's signature and required library",
    description=(
        "Look up one indicator in MindStrat's reference catalogues: its "
        "documented signature and which library must implement it. Convergent "
        "indicators use pandas-ta; path-dependent ones (SuperTrend, "
        "ParabolicSAR, OBV, AccuDist, session VWAP, ZigZag, KAMA...) use talipp "
        "with engine.persist, because their value depends on the whole history. "
        "Call it once per indicator before writing its code, instead of "
        "deciding from memory: a path-dependent indicator built with pandas-ta "
        "passes the backtest and breaks in live. Works without the app. Returns "
        "the classification, the binding library, the reference text and the "
        "trap when both libraries share a name; unknown names get did_you_mean."
    ),
    annotations=READ_ONLY,
)
async def lookup_indicator(
    name: Annotated[
        str,
        Field(description="Indicator in either catalogue's spelling, e.g. 'psar' or 'ParabolicSAR', 'rsi'."),
    ],
    library: Annotated[
        Literal["pandas_ta", "talipp"] | None,
        Field(description="Return this library's reference. It never changes which library is binding."),
    ] = None,
) -> dict:
    return knowledge_tools.lookup_indicator(name, library)


@mcp.tool(
    name="editor_load_code",
    title="Load strategy code into the Strategy Creator editor",
    description=(
        "Load MSF strategy code into the Strategy Creator editor, as pasting it "
        "there would, and return the parameters, capital settings and auxiliary "
        "dataset slots the code declares. First step of the editor loop: then "
        "editor_run_backtest, editor_set_parameters, and editor_save_to_library "
        "once it holds up. It replaces whatever the editor holds, unsaved work "
        "included, and the user's screen shows the new code. Read "
        "mindstrat://msf/parity and mindstrat://msf/template before writing "
        "any: code that ignores them passes the backtest and diverges in live. "
        "The code is checked when it runs, not when it loads. To backtest a "
        "saved strategy as it is, run_backtest skips the screen, though it still "
        "replaces the code held in the editor session."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def editor_load_code(
    code: Annotated[
        str,
        Field(
            description=(
                "Complete MSF 1.1 source: msf_version = \"1.1\", the module sections, and "
                "trading_strategy(...) whose row loop starts with engine.on_bar."
            )
        ),
    ],
    confirm: Confirm = False,
) -> dict:
    return await creator_tools.editor_load_code(client, code, confirm)


@mcp.tool(
    name="editor_set_parameters",
    title="Change strategy parameters in the editor",
    description=(
        "Change parameter values of the strategy loaded in the editor. The "
        "backend writes them into the in-memory code, so the next "
        "editor_run_backtest uses them and the screen shows them. Use it for a "
        "few deliberate changes between runs; to search a range of values, use "
        "the Optimizer (prepare_optimization). It overwrites the previous "
        "values. Returns the parameters, capital and options after the change, "
        "and the names applied."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def editor_set_parameters(
    updates: Annotated[
        dict,
        Field(
            description=(
                "{parameter_name: new_value}, at least one, using names the code declares. "
                "Pass each value in its parameter's type (14, not 14.0 or '14'): it is "
                "written into the code as given."
            )
        ),
    ],
) -> dict:
    return await creator_tools.editor_set_parameters(client, updates)


@mcp.tool(
    name="editor_run_backtest",
    title="Backtest the strategy in the editor, with costs and intrabar",
    description=(
        "Backtest the strategy loaded in the editor, with its parameter edits, "
        "on a dataset and return its metrics and any execution error. Prefer it "
        "over run_backtest whenever costs or intrabar matter: it takes "
        "capital_cfg, so pass your exchange's real commission and slippage, "
        "because the app's defaults are zero. Turn on "
        "intrabar_simulation for any strategy with a take-profit or stop-loss, "
        "or the engine assumes the stop was hit first. It overwrites the app's "
        "single last-backtest slot, which the user's Save button reads. Trades "
        "and chart series are left out: page them with get_backtest_trades or "
        "get_backtest_orders. Takes up to 120 s."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def editor_run_backtest(
    dataset_id: DatasetId,
    start_time: Annotated[
        int | None,
        Field(description="First bar to include, as epoch SECONDS (not milliseconds). Omit for the dataset's start."),
    ] = None,
    end_time: Annotated[
        int | None,
        Field(description="Last bar to include, epoch SECONDS. Omit for the dataset's end."),
    ] = None,
    capital_cfg: Annotated[
        dict | None,
        Field(
            description=(
                f"Costs and sizing for this run only, not saved: {_CAPITAL_KEYS}. Omit and "
                "the Strategy Creator's stored settings apply, which default to commission 0 and "
                "no slippage."
            )
        ),
    ] = None,
    auxiliary_snapshot_ids: Annotated[
        dict | None,
        Field(
            description=(
                "{slot_name: dataset_id} for the auxiliary slots the code declares "
                "(editor_load_code lists them). Each dataset must be from the same market."
            )
        ),
    ] = None,
    intrabar_simulation: Annotated[
        bool,
        Field(
            description=(
                "Replay each bar at a finer timeframe so stops and targets fill in the order "
                "they really hit. Overrides the screen's setting for this run."
            )
        ),
    ] = False,
    intrabar_timeframe: Annotated[
        str | None,
        Field(
            description=(
                "Finer timeframe for intrabar, e.g. '1m' (get_intrabar_timeframes lists the "
                "valid ones; its candles must be downloaded). Omit for the app's default."
            )
        ),
    ] = None,
) -> dict:
    return await creator_tools.editor_run_backtest(
        client, dataset_id, start_time, end_time, capital_cfg,
        auxiliary_snapshot_ids, intrabar_simulation, intrabar_timeframe,
    )


@mcp.tool(
    name="editor_save_to_library",
    title="Save the editor's strategy to the strategy library",
    description=(
        "Save the strategy in the editor as a new saved strategy, keeping the "
        "trades and metrics of its last editor_run_backtest. Run that backtest "
        "first, or run_backtest: saving is refused (409) when there was no run "
        "with trades, when code was loaded after the run, when dataset_id is "
        "not the run's dataset, or when capital_cfg disagrees with the costs "
        "the run used; run editor_run_backtest again and save. Every call creates "
        "another saved strategy; to keep an optimization cycle use "
        "save_cycle_as_strategy, and to rename one update_strategy_meta. Returns "
        "saved_strategy_id, which prepare_optimization, the Strategy Manager "
        "tools and deploy_live_strategy take."
    ),
    annotations=_hints(read_only=False, destructive=False, idempotent=False, open_world=False),
)
async def editor_save_to_library(
    name: Annotated[
        str, Field(description="Name shown in the strategy library and the Strategy Manager. Not empty.")
    ],
    dataset_id: Annotated[
        str,
        Field(description="The dataset id of the last editor_run_backtest. Its symbol and timeframe are recorded."),
    ],
    symbol: Annotated[
        str | None, Field(description="Override the recorded symbol. Defaults to the dataset's.")
    ] = None,
    timeframe: Annotated[
        str | None, Field(description="Override the recorded timeframe. Defaults to the dataset's.")
    ] = None,
    capital_cfg: Annotated[
        dict | None,
        Field(
            description=(
                "Capital to save with the strategy. Its commission, slippage and risk-free rate "
                "must equal the last run's. Omit to save the run's own."
            )
        ),
    ] = None,
    auxiliary_snapshot_ids: Annotated[
        dict | None,
        Field(
            description=(
                "{slot_name: dataset_id} to save with the strategy. Not taken from the run: "
                "omit it and the strategy is saved without auxiliaries."
            )
        ),
    ] = None,
    favorite: Annotated[bool, Field(description="Mark it as a favorite in the Strategy Manager.")] = False,
) -> dict:
    return await creator_tools.editor_save_to_library(
        client, name, dataset_id, symbol, timeframe, capital_cfg,
        auxiliary_snapshot_ids, favorite,
    )


@mcp.tool(
    name="list_saved_strategies",
    title="List the strategies saved in the library",
    description=(
        "List the strategies saved in the library, favorites first and then "
        "newest first, with name, symbol, timeframe, auxiliary use and dates. "
        "Metadata only: to filter or sort by metrics and robustness use "
        "list_manager_strategies, and for one strategy's code use "
        "get_saved_strategy. Returns strategies (strategy_id as text), "
        "total_matching and has_more."
    ),
    annotations=READ_ONLY,
)
async def list_saved_strategies(
    symbol: Annotated[
        str | None, Field(description="Only symbols containing this text, any case.")
    ] = None,
    timeframe: Annotated[
        str | None,
        Field(description="Only timeframes containing this text. A substring: '5m' also matches '15m'."),
    ] = None,
    favorite_only: Annotated[bool, Field(description="Only strategies marked as favorite.")] = False,
    name_contains: Annotated[
        str | None, Field(description="Only names containing this text, any case.")
    ] = None,
    limit: Annotated[
        int | None, Field(description="Strategies to return: 20 by default, 50 at most.")
    ] = None,
    offset: Annotated[int, Field(description="Skip this many, to page through the list.")] = 0,
) -> dict:
    return await creator_tools.list_saved_strategies(
        client, symbol, timeframe, favorite_only, name_contains, limit, offset
    )


@mcp.tool(
    name="get_saved_strategy",
    title="Read a saved strategy and its Python code",
    description=(
        "Read one saved strategy: name, description, default parameters, symbol "
        "and timeframe, its auxiliary slots and, on request, its Python source. "
        "Use it to read or reuse a strategy's code; for its metrics, robustness "
        "results and costs use get_strategy_detail. Without include_code it "
        "returns code_lines instead of the code; an unknown id is a 404 "
        "(STRATEGY_NOT_FOUND)."
    ),
    annotations=READ_ONLY,
)
async def get_saved_strategy(
    strategy_id: Annotated[
        str,
        Field(description="Saved strategy id as text, e.g. '47': the id get_strategy_detail takes as a number."),
    ],
    include_code: IncludeCode = False,
) -> dict:
    return await creator_tools.get_saved_strategy(client, strategy_id, include_code)


@mcp.tool(
    name="list_backtest_datasets",
    title="List the datasets available for backtesting",
    description=(
        "List every downloaded dataset as a backtest input: dataset_id, symbol, "
        "timeframe, exchange, rows and ISO start and end dates. Use it to choose "
        "the dataset_id that editor_run_backtest, run_backtest and "
        "configure_optimization take. It returns all matches at once; for "
        "datasets with their missing and duplicate counts use list_datasets, "
        "and for one dataset's record use get_dataset_summary."
    ),
    annotations=READ_ONLY,
)
async def list_backtest_datasets(
    symbol: Annotated[
        str | None, Field(description="Only symbols starting with this text, e.g. ETH.")
    ] = None,
    timeframe: Annotated[
        str | None, Field(description=f"Only this timeframe: {_TIMEFRAMES}.")
    ] = None,
) -> dict:
    return await creator_tools.list_datasets_for_backtests(client, symbol, timeframe)


@mcp.tool(
    name="get_dataset_summary",
    title="Check one dataset's date coverage and data quality",
    description=(
        "Read one dataset's coverage and quality record as Market Assets keeps "
        "it: symbol, timeframe, market, date range (epoch seconds), rows, "
        "missing and duplicate bars, and size. Check it before analysing or "
        "backtesting: the range must cover your window and missing should be 0 "
        "(repair with maintain_dataset). A duplicates of 0 can also mean they "
        "were never counted. To list many datasets use list_datasets."
    ),
    annotations=READ_ONLY,
)
async def get_dataset_summary(dataset_id: DatasetId) -> dict:
    return await creator_tools.get_dataset_summary(client, dataset_id)


@mcp.tool(
    name="get_intrabar_timeframes",
    title="List the intrabar simulation timeframes for a chart timeframe",
    description=(
        "List the intrabar timeframes the app accepts for a chart timeframe, "
        "and the default it uses when none is given. Call it before turning "
        "intrabar on in editor_run_backtest, configure_optimization or "
        "validate_finalist: only these values run. The list holds every finer "
        "timeframe, not only the ones you have: download the chosen one's "
        "candles with start_download first, or the backtest is refused "
        "(intrabar.data_missing). Returns chart_timeframe, default_intrabar and "
        "available_timeframes."
    ),
    annotations=READ_ONLY,
)
async def get_intrabar_timeframes(
    chart_timeframe: Annotated[
        str, Field(description=f"The strategy's chart timeframe: {_TIMEFRAMES}.")
    ],
) -> dict:
    return await creator_tools.get_intrabar_timeframes(client, chart_timeframe)


@mcp.tool(
    name="get_price_window",
    title="Read a window of OHLCV candles from a dataset",
    description=(
        "Read up to 500 OHLCV candles from a dataset. Use it to look at price "
        "action around a trade or a date; to analyse a whole dataset, load it "
        "in run_python instead. With both bounds you get the first bars inside "
        "them; with only start_time, the bars from there; with only end_time or "
        "neither, the latest bars up to it. Returns from and to (epoch seconds), "
        "count and bars with open_time, open, high, low, close, volume and the "
        "dataset's other columns."
    ),
    annotations=READ_ONLY,
)
async def get_price_window(
    dataset_id: DatasetId,
    start_time: Annotated[
        str | None,
        Field(description="Window start: ISO-8601 (UTC when no zone is given) or epoch SECONDS."),
    ] = None,
    end_time: Annotated[
        str | None,
        Field(description="Window end: ISO-8601 (UTC when no zone is given) or epoch SECONDS."),
    ] = None,
    max_rows: Annotated[int, Field(description="Candles to return, 1 to 500.")] = 200,
) -> dict:
    return await creator_tools.get_price_window(
        client, dataset_id, start_time, end_time, max_rows
    )


@mcp.tool(
    name="list_backtests",
    title="List the backtest held in memory (the latest run)",
    description=(
        "List the backtest the app keeps in memory, which is at most one: the "
        "latest run of editor_run_backtest or run_backtest, with its dataset, "
        "return, drawdown, Sharpe, Sortino, trades and win rate. Earlier runs "
        "are not kept; to compare saved strategies use list_manager_strategies. "
        "For that run's full metrics use get_backtest. Returns backtests, "
        "total_matching and has_more."
    ),
    annotations=READ_ONLY,
)
async def list_backtests(
    strategy_id: Annotated[
        str | None,
        Field(description="Filter by strategy id. The in-memory run carries none, so any value returns no rows."),
    ] = None,
    dataset_id: Annotated[
        str | None, Field(description="Only if the run used this dataset id.")
    ] = None,
    min_sharpe: Annotated[
        float | None,
        Field(description="Only if the run's Sharpe is at least this; a run without one is excluded."),
    ] = None,
    sort_by: Annotated[
        str,
        Field(description="recent, sharpe_desc, return_desc or drawdown_asc. With one row it changes nothing."),
    ] = "recent",
    limit: Annotated[int | None, Field(description="Rows to return: 20 by default, 30 at most.")] = None,
    offset: Annotated[int, Field(description="Skip this many rows.")] = 0,
) -> dict:
    return await creator_tools.list_backtests(
        client, strategy_id, dataset_id, min_sharpe, sort_by, limit, offset
    )


@mcp.tool(
    name="get_backtest",
    title="Read the latest backtest's metrics and settings",
    description=(
        "Read the metrics and configuration of the latest backtest the app "
        "holds: dataset, costs used, net profit, ROI, profit factor, drawdown, "
        "Sharpe, Sortino, win rate and trades, plus gross profit and loss, "
        "commission paid and largest win and loss. Call it after "
        "editor_run_backtest or run_backtest; for its trades use "
        "get_backtest_trades and for its fills get_backtest_orders. The slot is "
        "shared with the user's screen, so it may hold their own last run. Only "
        "'latest' exists: a 404 when nothing has run since the app started. The "
        "equity curve is left out."
    ),
    annotations=READ_ONLY,
)
async def get_backtest(
    backtest_id: Annotated[
        str, Field(description="Leave at 'latest': the most recent run is the only one stored.")
    ] = "latest",
) -> dict:
    return await creator_tools.get_backtest(client, backtest_id)


@mcp.tool(
    name="get_backtest_trades",
    title="List the latest backtest's trades (round trips)",
    description=(
        "Page through the closed trades of the latest backtest, up to 30 per "
        "call: one row per entry-to-exit round trip with prices, signals, P&L, "
        "MAE, MFE and bars held. Filter by side, outcome, P&L and signal text; "
        "summary_of_matching covers every matching trade, not just the page. "
        "For the individual fills behind them (pyramid legs, partial closes) "
        "use get_backtest_orders. The run's metrics come from get_backtest; do "
        "not recompute them from this list."
    ),
    annotations=READ_ONLY,
)
async def get_backtest_trades(
    backtest_id: Annotated[
        str, Field(description="Leave at 'latest': it is the only backtest stored.")
    ] = "latest",
    side: Annotated[
        Literal["long", "short"] | None, Field(description="Only long or only short trades.")
    ] = None,
    outcome: Annotated[
        Literal["winners", "losers", "breakeven"] | None,
        Field(description="Only trades with profit above 0, below 0, or exactly 0."),
    ] = None,
    min_pnl_pct: Annotated[
        float | None,
        Field(description="Only trades whose pnl_pct (currency profit / entry price × 100) is at least this."),
    ] = None,
    max_pnl_pct: Annotated[
        float | None, Field(description="Only trades whose pnl_pct is at most this.")
    ] = None,
    entry_signal_contains: Annotated[
        str | None, Field(description="Only trades whose entry signal contains this text, any case.")
    ] = None,
    exit_signal_contains: Annotated[
        str | None, Field(description="Only trades whose exit signal contains this text, any case.")
    ] = None,
    sort_by: Annotated[
        str,
        Field(description="chronological, pnl_desc, pnl_asc or duration_desc (longest held first)."),
    ] = "chronological",
    limit: Annotated[int, Field(description="Trades per page, 1 to 30.")] = 30,
    offset: Annotated[int, Field(description="Skip this many matching trades.")] = 0,
) -> dict:
    return await creator_tools.get_backtest_trades(
        client,
        backtest_id,
        side,
        outcome,
        min_pnl_pct,
        max_pnl_pct,
        entry_signal_contains,
        exit_signal_contains,
        sort_by,
        limit,
        offset,
    )


@mcp.tool(
    name="get_backtest_orders",
    title="List the latest backtest's fills: pyramids, partial closes, commission",
    description=(
        "Page through the individual fills of the latest backtest, up to 100 "
        "per call, as the Orders tab shows them: one row per execution with "
        "time, type, price, size, signal and the commission it paid. Use it "
        "instead of get_backtest_trades when how a position was built matters: "
        "pyramid legs and partial closes are separate rows here, marked by "
        "leg_index, is_pyramid, is_partial_close and is_final_close. Every "
        "response carries not_executed_by_reason for the run. If the strategy "
        "sets engine.max_intraday_filled_orders, check the daily cap never "
        "applied: no 'MAX ORDERS' close and no max_intraday_filled_orders "
        "reason; if it did, raise the cap (mindstrat://msf/canon §6.12). Never "
        "sum rows into a metric: one position is several rows."
    ),
    annotations=READ_ONLY,
)
async def get_backtest_orders(
    backtest_id: Annotated[
        str, Field(description="Leave at 'latest': it is the only backtest stored.")
    ] = "latest",
    type: Annotated[
        Literal["buy", "sell", "close"] | None,
        Field(description="Only this fill type: buy (long entry or leg), sell (short entry or leg) or close."),
    ] = None,
    signal_contains: Annotated[
        str | None, Field(description="Only fills whose signal contains this text, any case, e.g. 'MAX ORDERS'.")
    ] = None,
    only_pyramids: Annotated[bool, Field(description="Only pyramid legs added to an open position.")] = False,
    only_partial_closes: Annotated[
        bool, Field(description="Only partial closes, which leave part of the position open.")
    ] = False,
    limit: Annotated[int, Field(description="Fills per page, 1 to 100.")] = 30,
    offset: Annotated[int, Field(description="Skip this many matching fills.")] = 0,
    status: Annotated[
        Literal["executed", "not_executed", "all"] | None,
        Field(
            description=(
                "Default: executed fills. 'not_executed' lists the orders the engine refused, each "
                "with its reason (spot_no_short, qty_below_min, max_intraday_filled_orders); "
                "'all' merges both."
            )
        ),
    ] = None,
) -> dict:
    return await creator_tools.get_backtest_orders(
        client,
        backtest_id,
        type,
        signal_contains,
        only_pyramids,
        only_partial_closes,
        limit,
        offset,
        status,
    )


@mcp.tool(
    name="run_backtest",
    title="Backtest a saved strategy or MSF code in the Strategy Creator",
    description=(
        "Backtest a saved strategy, or a piece of MSF code, on a dataset in one "
        "call, and return status, duration, metrics and costs_applied: the "
        "commission and slippage the run actually paid. "
        "Like everything you do, the user sees it: the code, its dataset and "
        "the results land in the Strategy Creator screen, replacing what was "
        "loaded there, including unsaved work, so say so first if they have "
        "any. Use it to check a saved strategy on another dataset or try a "
        "variant; editor_save_to_library then keeps it. A saved strategy runs "
        "at its own saved costs and raw code at the Strategy Creator's "
        "settings (commission 0 by default), unless capital_cfg says "
        "otherwise; an older app version ignores both, runs at the Creator's "
        "settings and says so in warning. Intrabar is always off: for "
        "intrabar numbers use editor_run_backtest. Times out at 90 s."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def run_backtest(
    dataset_id: DatasetId,
    strategy_id: Annotated[
        str | None,
        Field(description="Saved strategy id as text, e.g. '47'. Give this or code, not both."),
    ] = None,
    code: Annotated[
        str | None,
        Field(description="Raw MSF 1.1 source to run instead of a saved strategy (same rules as editor_load_code)."),
    ] = None,
    parameters: Annotated[
        dict | None,
        Field(description="{parameter_name: value} overrides applied to the strategy before the run."),
    ] = None,
    auxiliary_dataset_ids: Annotated[
        dict | None,
        Field(
            description=(
                "{slot_name: dataset_id} covering exactly the auxiliary slots the code declares, "
                "no more and no fewer."
            )
        ),
    ] = None,
    strategy_name: Annotated[
        str | None, Field(description="Accepted for the code path but not used by the app today.")
    ] = None,
    capital_cfg: Annotated[
        dict | None,
        Field(
            description=(
                f"Costs and sizing for this run only: {_CAPITAL_KEYS}. Omit to use the saved "
                "strategy's own costs, or for raw code the Strategy Creator's settings "
                "(commission 0 by default)."
            )
        ),
    ] = None,
) -> dict:
    return await creator_tools.run_backtest(
        client, dataset_id, strategy_id, code, parameters, auxiliary_dataset_ids, strategy_name,
        capital_cfg,
    )


@mcp.tool(
    name="run_python",
    title="Run Python analysis on your market data (pandas, pandas-ta)",
    description=(
        "Run Python in a persistent analysis kernel with pandas, numpy and "
        "pandas_ta loaded and the ms SDK to read MindStrat data "
        "(ms.datasets.list(), ms.datasets.load(dataset_id)). Use it to "
        "characterise a dataset before designing a strategy: date range, "
        "volatility, time trending versus ranging, and the median bar range, "
        "the noise a take-profit must clear. Do not use it to recompute metrics "
        "the app already returns (get_backtest, get_strategy_detail) or a "
        "dataset's range (get_dataset_summary). Variables persist between calls "
        "until reset_kernel or kill discards them; no network, "
        "no disk writes, 120 s and 2 GB per run. Write vectorized pandas: "
        ".apply() and .iterrows() time out on minute data, and a timeout calls "
        "for a lighter approach, not a retry. Returns status, stdout, result "
        "and any error."
    ),
    annotations=_hints(read_only=False, destructive=False, idempotent=False, open_world=False),
)
async def run_python(
    code: Annotated[str, Field(description="Python to run. Ignored when action is 'kill'.")] = "",
    reset_kernel: Annotated[
        bool, Field(description="Clear every variable before running, for a clean namespace.")
    ] = False,
    action: Annotated[
        Literal["run", "kill"],
        Field(description="'run' executes code; 'kill' stops the kernel and frees its memory."),
    ] = "run",
) -> dict:
    return await creator_tools.run_python(client, code, reset_kernel, action)


# --------------------------------------------------------------------------
# Strategy Manager
# --------------------------------------------------------------------------


_ROBUST_TESTS = (
    "HoldOut, WalkForwardRolling, MonteCarloTrades (Trade Monte Carlo), IntrabarSimulation "
    "or PricePaths (Market Monte Carlo)"
)


@mcp.tool(
    name="list_manager_strategies",
    title="Search saved strategies by metrics and robustness tests",
    description=(
        "Search the saved strategies in the Strategy Manager by name, symbol, "
        "timeframe, favorites, robustness tests run and metric thresholds, "
        "sorted as you choose. Use it to shortlist strategies by results; for "
        "plain library metadata use list_saved_strategies, and for one "
        "strategy's full report get_strategy_detail. Favorites always come "
        "first. Returns items with metrics and a robustness summary, total, "
        "and has_more when another page follows."
    ),
    annotations=READ_ONLY,
)
async def list_manager_strategies(
    search: Annotated[
        str | None, Field(description="Only names containing this text, any case.")
    ] = None,
    symbol: Annotated[str | None, Field(description="Only symbols containing this text.")] = None,
    timeframe: Annotated[
        str | None,
        Field(description="Only timeframes containing this text. A substring: '5m' also matches '15m'."),
    ] = None,
    robust: Annotated[
        list[str] | None,
        Field(description=f"Only strategies that ran these robustness tests: {_ROBUST_TESTS}."),
    ] = None,
    favorite: Annotated[bool, Field(description="Only strategies marked as favorite.")] = False,
    metrics_filter: Annotated[
        str | dict | None,
        Field(
            description=(
                'Metric thresholds as {"strategy": {key: {"op": ">=", "val": 10}}}, or '
                '{"op": "BETWEEN", "min": a, "max": b}; an object or its JSON string. Keys: '
                "profit, roi, trades, winrate (0-100), pf, drawdown, avg. Operators: >=, <=, >, "
                "<, ==, !=, BETWEEN. An unknown key matches nothing: see list_metric_filters."
            )
        ),
    ] = None,
    sort: Annotated[
        str | None,
        Field(
            description=(
                "Sort field, '-' first for descending: saved_at, created, started, "
                "strategy_name, symbol, profit, roi, trades, winrate, pf or drawdown. "
                "Default -saved_at."
            )
        ),
    ] = None,
    page: Annotated[int, Field(description="Page number, from 1, in pages of limit strategies.")] = 1,
    limit: Annotated[
        int | None,
        Field(description="Strategies per page: 20 by default, 100 at most."),
    ] = None,
) -> dict:
    return await manager_tools.list_manager_strategies(
        client, search, symbol, timeframe, robust, favorite, metrics_filter, sort, page, limit
    )


@mcp.tool(
    name="get_strategy_detail",
    title="Read a strategy's full report: metrics and robustness results",
    description=(
        "Read a saved strategy's full report as the Strategy Manager shows it: "
        "parameters and ranges, metrics (net profit, ROI, profit factor, "
        "drawdown, Sharpe, Sortino, win rate, trades), extended metrics (gross "
        "profit and loss, commission paid, largest win and loss, open position), capital "
        "and costs, and every robustness result: Hold-Out train, validation and "
        "full period, rolling walk-forward folds, the Trade Monte Carlo score "
        "and tier, and the Market Monte Carlo digest. Use it to judge a "
        "strategy before deploying; for its fills use get_strategy_orders, and "
        "for its code or library metadata alone get_saved_strategy. "
        "Read the robustness numbers as given, never recomputed from trades. "
        "avg_bars is not computed yet and always reads 0. The first open "
        "replays the strategy and can take up to 120 s."
    ),
    annotations=READ_ONLY,
)
async def get_strategy_detail(strategy_id: SavedStrategyId, include_code: IncludeCode = False) -> dict:
    return await manager_tools.get_strategy_detail(client, strategy_id, include_code)


@mcp.tool(
    name="get_strategy_orders",
    title="List a saved strategy's fills, with filters and a summary",
    description=(
        "Page through a saved strategy's individual fills, with filters and a "
        "summary over everything that matched, not just the page. These are "
        "orders, not trades: entries are buy or sell rows and exits are close "
        "rows, so summing them double-counts. Profit lives on the final close "
        "rows, and the outcome and profit filters keep only those, as the "
        "app's metrics count them. Each row carries time, type, price, size, "
        "signal and commission, plus profit on final closes; the summary gives "
        "closed trades, total and average profit and win rate. The headline "
        "metrics come from get_strategy_detail; for the latest backtest's "
        "fills use get_backtest_orders. It reads the strategy's full detail, "
        "which can take up to 120 s."
    ),
    annotations=READ_ONLY,
)
async def get_strategy_orders(
    strategy_id: SavedStrategyId,
    event_type: Annotated[
        Literal["open", "close"] | None,
        Field(description="'open' for entries (buy and sell rows, pyramid legs included), 'close' for exits."),
    ] = None,
    outcome: Annotated[
        Literal["winners", "losers", "breakeven"] | None,
        Field(description="Only final closes with profit above 0, below 0, or exactly 0."),
    ] = None,
    min_profit: Annotated[
        float | None,
        Field(description="Only final closes with at least this profit, in the account currency."),
    ] = None,
    max_profit: Annotated[
        float | None,
        Field(description="Only final closes with at most this profit, in the account currency."),
    ] = None,
    signal_contains: Annotated[
        str | None, Field(description="Only rows whose signal contains this text, any case.")
    ] = None,
    sort_by: Annotated[
        Literal["chronological", "profit_desc", "profit_asc"],
        Field(description="Chronological, or by profit, highest or lowest first."),
    ] = "chronological",
    limit: Annotated[int | None, Field(description="Rows per page: 20 by default, 100 at most.")] = None,
    offset: Annotated[int, Field(description="Skip this many matching rows.")] = 0,
) -> dict:
    return await manager_tools.get_strategy_orders(
        client, strategy_id, event_type, outcome, min_profit, max_profit,
        signal_contains, sort_by, limit, offset,
    )


@mcp.tool(
    name="list_optimizations",
    title="List optimization runs and their robustness tests",
    description=(
        "List optimization runs, newest first by default: method, status, "
        "cycles, best profit, symbol, timeframe, duration, how each ended and "
        "the robustness tests it ran. Use it to find an opt_id; for one run's "
        "totals use get_optimization_summary, for its cycles "
        "list_optimization_cycles, and for a run in progress "
        "get_optimization_status. Returns items, total, and has_more when "
        "another page follows."
    ),
    annotations=READ_ONLY,
)
async def list_optimizations(
    search: Annotated[
        str | None,
        Field(description="Text matched against strategy name, method, symbol and tags."),
    ] = None,
    symbol: Annotated[str | None, Field(description="Exact symbol, any case, e.g. BTCUSDT.")] = None,
    timeframe: Annotated[str | None, Field(description="Exact timeframe, e.g. 4h.")] = None,
    status: Annotated[
        str | None,
        Field(description="Only runs in this status: running, completed, stopped, failed or unknown."),
    ] = None,
    method: Annotated[
        str | None,
        Field(description="Exact search method, any case: Random, Brute Force, Sequential MC or Sequential Jump."),
    ] = None,
    robust: Annotated[
        list[str] | None,
        Field(description=f"Only runs that ran all of these tests: {_ROBUST_TESTS}."),
    ] = None,
    sort: Annotated[
        str | None,
        Field(description="started, cycles, best_profit or strategy_name; '-' first for descending. Default -started."),
    ] = None,
    page: Annotated[int, Field(description="Page number, from 1, in pages of limit runs.")] = 1,
    limit: Annotated[
        int | None, Field(description="Runs per page: 20 by default, 100 at most.")
    ] = None,
) -> dict:
    return await manager_tools.list_optimizations(
        client, search, symbol, timeframe, status, method, robust, sort, page, limit
    )


@mcp.tool(
    name="get_optimization_summary",
    title="Read an optimization run's summary and where its evidence lives",
    description=(
        "Read one optimization run's summary without loading its cycles: "
        "method, status, cycles completed, best profit, active robustness "
        "tests, and where each test's results live (rolling walk-forward folds "
        "at run level, Hold-Out and Trade Monte Carlo per cycle, a Market Monte "
        "Carlo digest). Safe on huge runs. Use it to confirm a run finished "
        "with real evidence: a rolling run killed by lack of RAM reads finished "
        "with 0 folds and no error. For cycle rows use "
        "list_optimization_cycles; for live progress get_optimization_status."
    ),
    annotations=READ_ONLY,
)
async def get_optimization_summary(opt_id: OptId) -> dict:
    return await manager_tools.get_optimization_summary(client, opt_id)


@mcp.tool(
    name="get_price_paths_catalog",
    title="Market Monte Carlo settings, stress presets and real crashes",
    description=(
        "List what a Market Monte Carlo run can be configured with: every field "
        "with its default and meaning, the stress presets and the real crashes "
        "they are anchored on, the historical events the replicas splice in, "
        "the jitter levels and depths, and the fixed verdict thresholds. Read "
        "it before setting robustness.price_paths in configure_optimization, "
        "then check the result with validate_price_paths. Only three thresholds "
        "are the user's own (dd_limit_pct, max_breach_pct, min_profitable_pct); "
        "the others are fixed and versioned. Pass include_scenario_schema only "
        "to write a custom stress scenario. Not for results: a finished run is "
        "read with get_price_paths_result."
    ),
    annotations=READ_ONLY,
)
async def get_price_paths_catalog(
    include_scenario_schema: Annotated[
        bool,
        Field(
            description=(
                "Also return the scenario language's JSON schema. Needed only to write "
                "stress.custom, and it makes the reply much larger."
            )
        ),
    ] = False,
) -> dict:
    return await price_paths_tools.get_price_paths_catalog(client, include_scenario_schema)


@mcp.tool(
    name="validate_price_paths",
    title="Check a Market Monte Carlo setup before running it",
    description=(
        "Check a Market Monte Carlo configuration against one saved strategy "
        "before starting it: the refusals the start would give (as codes), the "
        "warnings (zero commission or slippage, under 30 trades, a limit no "
        "number of paths can prove, replica data not downloaded, no "
        "optimization behind the strategy) and an estimate of paths and "
        "minutes, timed on one real backtest. Use it after choosing "
        "robustness.price_paths and before start_optimization. It uses the "
        "strategy's saved costs, needs a Pro or Elite plan, and starts nothing."
    ),
    annotations=READ_ONLY,
)
async def validate_price_paths(
    strategy_id: SavedStrategyId,
    price_paths: Annotated[
        dict | None,
        Field(
            description=(
                "The same object as configure_optimization's robustness.price_paths: depth "
                "'quick' (200 paths) or 'full' (1000); dd_limit_pct, max_breach_pct and "
                "min_profitable_pct (percents between 0 and 100); perturbation, stress, breaking "
                "and luck (with variants_tried). Omit for the defaults; get_price_paths_catalog "
                "lists every field."
            )
        ),
    ] = None,
    intrabar_timeframe: Annotated[
        str | None,
        Field(description="Estimate with intrabar at this timeframe. Omit to use the strategy's saved setting."),
    ] = None,
    workers: Annotated[
        int | None, Field(description="Workers to assume for the minutes estimate, 1 to 64 (8 by default).")
    ] = None,
) -> dict:
    return await price_paths_tools.validate_price_paths(
        client, strategy_id, price_paths, intrabar_timeframe, workers
    )


@mcp.tool(
    name="get_price_paths_result",
    title="Market Monte Carlo verdict: similar histories, stress and luck",
    description=(
        "Read a finished Market Monte Carlo run's verdict as the app computes "
        "it: the gate and its three pillars (similar histories, stress, luck), "
        "never averaged; the user's limits; each key number beside its "
        "threshold; and the run's quality (complete, identity check, failed "
        "paths, how market-like the altered histories are). With detail it adds "
        "every perturbation family, stress scenario and breaking point, the "
        "luck tests (market permutation, deflated Sharpe, PBO) and the risk "
        "figures. A run with quality.complete=false or failed paths is not a "
        "verdict. Never returns paths; to inspect one history use "
        "get_cycle_detail on the same opt_id."
    ),
    annotations=READ_ONLY,
)
async def get_price_paths_result(
    opt_id: Annotated[
        int,
        Field(description="The Market Monte Carlo run's opt_id, as start_optimization or list_optimizations return it."),
    ],
    detail: Annotated[
        bool,
        Field(description="true: everything. false: only the gate, limits, key numbers and quality."),
    ] = True,
) -> dict:
    return await price_paths_tools.get_price_paths_result(client, opt_id, detail)


@mcp.tool(
    name="list_optimization_cycles",
    title="List optimization cycles with Hold-Out and Monte Carlo results",
    description=(
        "Page through an optimization run's cycles, each with its parameters, "
        "metrics, Hold-Out block (is_* in-sample, val_* out-of-sample) and "
        "Trade Monte Carlo mc_score and mc_tier, the three families the "
        "Strategy Manager table shows. Use it to shortlist candidates: narrow "
        "by the cycle's own metrics, sort by an out-of-sample value or by "
        "mc_score, then read the shortlist with get_cycle_robustness. "
        "Filtering and sorting run in the app over the whole run, not just the "
        "page. On a Market Monte Carlo run the cycles are altered histories, "
        "not candidates: read its verdict with get_price_paths_result. Returns "
        "cycles, total and total_pages."
    ),
    annotations=READ_ONLY,
)
async def list_optimization_cycles(
    opt_id: OptId,
    page: Annotated[int, Field(description="Page number, from 1.")] = 1,
    page_size: Annotated[
        int | None, Field(description="Cycles per page, 10 to 100 (20 by default).")
    ] = None,
    sort_by: Annotated[
        str,
        Field(
            description=(
                "cycle, profit, metrics.<key> (e.g. metrics.sharpe), robust.HoldOut.<key> to sort "
                "by the out-of-sample value (e.g. robust.HoldOut.profit), or "
                "robust.MonteCarloTrades.score. Anything else sorts by cycle."
            )
        ),
    ] = "cycle",
    sort_order: Annotated[Literal["asc", "desc"], Field(description="Ascending or descending.")] = "asc",
    min_profit: Annotated[
        float | None, Field(description="Only cycles with at least this profit, in the account currency.")
    ] = None,
    max_profit: Annotated[
        float | None, Field(description="Only cycles with at most this profit, in the account currency.")
    ] = None,
    min_trades: Annotated[int | None, Field(description="Only cycles with at least this many trades.")] = None,
    max_drawdown: Annotated[
        float | None,
        Field(description="Only cycles whose drawdown, a positive currency amount, is at most this."),
    ] = None,
    min_winrate: Annotated[
        float | None, Field(description="Only cycles whose win rate is at least this, on a 0-100 scale.")
    ] = None,
) -> dict:
    return await manager_tools.list_optimization_cycles(
        client,
        opt_id,
        page,
        page_size,
        sort_by,
        sort_order,
        min_profit,
        max_profit,
        min_trades,
        max_drawdown,
        min_winrate,
    )


@mcp.tool(
    name="get_cycle_detail",
    title="Read one optimization cycle in full",
    description=(
        "Read one optimization cycle in full, as the detail view opens it: "
        "parameters, metrics, extended metrics, capital and its robustness "
        "results, with trade lists, charts and simulated curves left out. On a "
        "Market Monte Carlo run a cycle is one altered price history. For "
        "robustness alone, get_cycle_robustness is lighter and easier to read; "
        "to keep a cycle, use save_cycle_as_strategy. The first open replays "
        "the cycle and can take up to 120 s."
    ),
    annotations=READ_ONLY,
)
async def get_cycle_detail(opt_id: OptId, cycle: Cycle, include_code: IncludeCode = False) -> dict:
    return await manager_tools.get_cycle_detail(client, opt_id, cycle, include_code)


@mcp.tool(
    name="get_cycle_robustness",
    title="Hold-Out and Trade Monte Carlo evidence for one cycle",
    description=(
        "Read one cycle's robustness evidence, the thing to check before "
        "trusting a candidate. Hold-Out comes back as the train, validation "
        "and full-period value of every metric. Trade Monte Carlo comes back "
        "as its stability score and tier, the outcome distribution, the "
        "probability of a loss or a drawdown breach, and each perturbation "
        "mode with the score it earned. Simulated equity curves are not "
        "returned: equity_shape says whether the profit is one jump or many "
        "and how long it stays below its high. It covers only these two tests: "
        "rolling walk-forward lives in get_optimization_summary and the Market "
        "Monte Carlo in get_price_paths_result. For everything else about the "
        "cycle use get_cycle_detail; to compute on the curves, run_python with "
        "ms.manager.monte_carlo(opt_id, cycle)."
    ),
    annotations=READ_ONLY,
)
async def get_cycle_robustness(
    opt_id: OptId,
    cycle: Cycle,
    test: Annotated[
        Literal["HoldOut", "MonteCarloTrades"] | None,
        Field(description="Return only this test: HoldOut, or MonteCarloTrades (Trade Monte Carlo)."),
    ] = None,
    mode: Annotated[
        str | None,
        Field(
            description=(
                "With MonteCarloTrades, return only this mode, one the cycle ran: shuffle, "
                "bootstrap, time_slice, drop_pct, drop_best_trades, drop_cluster, "
                "noise_injection or cost_degradation."
            )
        ),
    ] = None,
) -> dict:
    return await manager_tools.get_cycle_robustness(client, opt_id, cycle, test, mode)


@mcp.tool(
    name="list_metric_filters",
    title="List the metric filter keys, bounds and operators",
    description=(
        "List every metric key a metrics_filter can use, with its type and "
        "bounds, the accepted operators, and a worked example of the filter "
        "list_manager_strategies takes. Read it before filtering strategies by "
        "metrics instead of inventing keys: an unknown key silently matches "
        "nothing."
    ),
    annotations=READ_ONLY,
)
async def list_metric_filters() -> dict:
    return await manager_tools.list_metric_filters(client)


@mcp.tool(
    name="list_portfolios",
    title="List portfolios with their metric summaries",
    description=(
        "List the user's portfolios, sorted by name, with description, number "
        "of strategies and a metric summary. Use it to find a portfolio_id: a "
        "portfolio combines saved strategies into one book, which get_portfolio "
        "opens and manage_portfolio creates or changes. Up to 100 come back "
        "with no paging, so narrow with name. Returns items, count and total."
    ),
    annotations=READ_ONLY,
)
async def list_portfolios(
    name: Annotated[str | None, Field(description="Only names containing this text, any case.")] = None,
    limit: Annotated[
        int | None, Field(description="Portfolios to return: 20 by default, 100 at most.")
    ] = None,
) -> dict:
    return await manager_tools.list_portfolios(client, name, limit)


@mcp.tool(
    name="get_portfolio",
    title="Read a portfolio's combined metrics and each strategy's contribution",
    description=(
        "Read one portfolio's combined analysis as the app computes it: "
        "summary, totals, combined metrics (CAGR, Calmar and MAE/MFE among "
        "them), each member's contribution over time and the drawdown window. "
        "Use it to see what each strategy adds to the book; to list portfolios "
        "use list_portfolios. The combined trade list and curves are left out. "
        "A member whose rebuild failed still takes its share of capital but "
        "contributes nothing, and errors names it, so check before quoting "
        "totals."
    ),
    annotations=READ_ONLY,
)
async def get_portfolio(
    portfolio_id: Annotated[
        int, Field(description="Portfolio id, as list_portfolios or manage_portfolio return it.")
    ],
) -> dict:
    return await manager_tools.get_portfolio(client, portfolio_id)


@mcp.tool(
    name="update_strategy_meta",
    title="Rename, describe or favorite a saved strategy",
    description=(
        "Rename a saved strategy, set its description, or set or clear its "
        "favorite mark; pass only the fields to change, at least one. The "
        "description is the research log the user reads on the strategy's "
        "card: record why this candidate was chosen and its validation status, "
        "and read the current text first with get_strategy_detail, since the "
        "new one replaces it. Code and parameters are changed through the "
        "editor tools, and deletion through delete_manager_items. Returns "
        "strategy_id and the fields updated."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def update_strategy_meta(
    strategy_id: SavedStrategyId,
    favorite: Annotated[
        bool | None, Field(description="true marks it as a favorite, false removes the mark.")
    ] = None,
    name: Annotated[str | None, Field(description="New name.")] = None,
    description: Annotated[
        str | None,
        Field(description="New description, replacing the old one. An empty string clears it."),
    ] = None,
) -> dict:
    return await manager_tools.update_strategy_meta(
        client, strategy_id, favorite, name, description
    )


@mcp.tool(
    name="save_cycle_as_strategy",
    title="Save an optimization cycle as a strategy",
    description=(
        "Save one optimization cycle as a saved strategy in the Strategy "
        "Manager, with its parameters and the metrics the run recorded, so it "
        "can be validated and deployed. Saving the same cycle again overwrites "
        "that saved strategy instead of adding another: its name and favorite "
        "mark reset, and robustness evidence attached since may be lost. It "
        "runs as a background job and waits up to wait_seconds; if it is still "
        "running, poll get_manager_job_status with kind='snapshot'. Market "
        "Monte Carlo cycles cannot be saved; for a rolling walk-forward run use "
        "create_strategy_from_rolling or attach_rolling_to_strategy. Returns the "
        "job, with saved_strategy_id once it is done."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def save_cycle_as_strategy(
    opt_id: OptId,
    cycle: Cycle,
    favorite: Annotated[bool, Field(description="Mark the saved strategy as a favorite.")] = False,
    wait_seconds: Annotated[
        int, Field(description="Seconds to wait for the job before returning; 0 returns at once.")
    ] = 20,
) -> dict:
    return await manager_tools.save_cycle_as_strategy(
        client, opt_id, cycle, favorite, wait_seconds
    )


@mcp.tool(
    name="create_strategy_from_rolling",
    title="Create a strategy from a rolling walk-forward run",
    description=(
        "Create a saved strategy from a rolling walk-forward run whose base was "
        "a template, carrying all its folds as robustness evidence; the app "
        "backtests the given parameters for the overview. Only for "
        "template-based runs: for a run against a strategy that is already "
        "saved, use attach_rolling_to_strategy. Repeating it overwrites "
        "the same saved strategy, resetting its name and favorite mark. It "
        "re-runs a full backtest, so it can take up to 120 s. Returns "
        "saved_strategy_id."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def create_strategy_from_rolling(
    opt_id: Annotated[
        int, Field(description="The rolling walk-forward run's opt_id. It must have walk-forward folds.")
    ],
    base_params: Annotated[
        dict | None,
        Field(description="{parameter: value} to backtest for the overview. Omit to use the code's defaults."),
    ] = None,
    favorite: Annotated[bool, Field(description="Mark the new strategy as a favorite.")] = False,
) -> dict:
    return await manager_tools.create_strategy_from_rolling(
        client, opt_id, base_params, favorite
    )


@mcp.tool(
    name="manage_portfolio",
    title="Create, update or delete a portfolio, or add or remove its strategies",
    description=(
        "Create, update or delete a portfolio, or add a saved strategy to one "
        "or remove it. 'update' replaces both name and description, so pass the "
        "description again or it is cleared. 'add_strategy' rebuilds that "
        "member's backtest, which can take minutes; if the rebuild fails the "
        "call says so. 'remove_strategy' takes a strategy out of the book and "
        "keeps the saved strategy. 'delete' removes the grouping, not its "
        "strategies, and needs confirm=true. Read the result with get_portfolio."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=False, open_world=False),
)
async def manage_portfolio(
    action: Annotated[
        Literal["create", "update", "add_strategy", "remove_strategy", "delete"],
        Field(description="What to do: create, update, add_strategy, remove_strategy or delete."),
    ],
    portfolio_id: Annotated[
        int | None,
        Field(description="Portfolio to act on. Required for update, add_strategy, remove_strategy and delete."),
    ] = None,
    name: Annotated[
        str | None, Field(description="Portfolio name. Required for create and update.")
    ] = None,
    description: Annotated[
        str | None,
        Field(description="Portfolio description, for create and update. On update, leaving it out clears it."),
    ] = None,
    strategy_id: Annotated[
        int | None, Field(description="Saved strategy id to add or remove. Only for add_strategy and remove_strategy.")
    ] = None,
    confirm: Annotated[
        bool, Field(description="Must be true to delete. Other actions ignore it.")
    ] = False,
) -> dict:
    return await manager_tools.manage_portfolio(
        client, action, portfolio_id, name, description, strategy_id, confirm
    )


@mcp.tool(
    name="delete_manager_items",
    title="Delete a saved strategy or an optimization run",
    description=(
        "Permanently delete a saved strategy, or a whole optimization run with "
        "all its cycles. It cannot be undone, and a deleted strategy also "
        "leaves every portfolio it was in. Use it to clean up; to delete "
        "downloaded candles use delete_dataset. It runs as a background job: "
        "poll get_manager_job_status with kind='deletion' and the job's id. "
        "Returns the job: id, status and progress."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def delete_manager_items(
    target_type: Annotated[
        Literal["strategy", "optimization"],
        Field(description="'strategy' for a saved strategy, 'optimization' for a run and its cycles."),
    ],
    target_id: Annotated[
        int,
        Field(description="The saved strategy id (list_manager_strategies) or the run's opt_id (list_optimizations)."),
    ],
    confirm: Confirm = False,
) -> dict:
    return await manager_tools.delete_manager_items(client, target_type, target_id, confirm)


@mcp.tool(
    name="get_manager_job_status",
    title="Check the progress of strategy saves and deletions",
    description=(
        "Read the Strategy Manager's background jobs: cycle saves from "
        "save_cycle_as_strategy, which carry saved_strategy_id once done, and "
        "deletions from delete_manager_items, which carry progress. For "
        "candle downloads use get_download_jobs. Jobs live in the app's memory "
        "and are lost if it restarts."
    ),
    annotations=READ_ONLY,
)
async def get_manager_job_status(
    kind: Annotated[
        Literal["snapshot", "deletion"],
        Field(description="'snapshot' for cycle saves, 'deletion' for deletions."),
    ],
    job_id: Annotated[
        str | None,
        Field(description="Job id the save or delete returned. Omit to list every job of that kind."),
    ] = None,
) -> dict:
    return await manager_tools.get_manager_job_status(client, kind, job_id)


# --------------------------------------------------------------------------
# Optimizer
# --------------------------------------------------------------------------


@mcp.tool(
    name="get_optimizer_capacity",
    title="Check RAM and worker capacity for an optimization",
    description=(
        "Report what this PC can give an optimization: total and available RAM, "
        "next to the workers and RAM cap the user set on the Optimizer screen "
        "and their limits (workers 1-64, RAM cap 10-99%). Memory grows with "
        "workers times dataset size, while robustness tests cost time, not "
        "memory. Read it before overriding workers in configure_optimization, "
        "and keep the user's settings unless there is a stated reason."
    ),
    annotations=READ_ONLY,
)
async def get_optimizer_capacity() -> dict:
    return await optimizer_tools.get_optimizer_capacity(client)


@mcp.tool(
    name="prepare_optimization",
    title="Prepare an optimization from a saved strategy",
    description=(
        "Gather what an optimization of a saved strategy needs, for review: "
        "base parameters, saved ranges, costs, robustness settings, auxiliary "
        "slots and whether each has a dataset, the size of the search space, "
        "warnings about ranges that will not search what you intend, and the "
        "catalogue of search methods, Trade Monte Carlo modes and walk-forward "
        "options. Call it first, then pass your choices to "
        "configure_optimization. It proposes no ranges: when the strategy has "
        "none saved, parameter_ranges is empty. dataset_id is only carried into "
        "the result; the search-space size, range warnings and auxiliary "
        "coverage come from the strategy's saved setup. validate_finalist "
        "needs no preparation."
    ),
    annotations=READ_ONLY,
)
async def prepare_optimization(
    strategy_id: SavedStrategyId,
    dataset_id: Annotated[
        str | None,
        Field(
            description=(
                "Dataset id to carry into the setup (list_backtest_datasets); only echoed, "
                "nothing is recomputed for it. Omit to use the strategy's saved dataset."
            )
        ),
    ] = None,
) -> dict:
    return await optimizer_tools.prepare_optimization(client, strategy_id, dataset_id)


@mcp.tool(
    name="configure_optimization",
    title="Configure an optimization: search, walk-forward, Monte Carlo, intrabar",
    description=(
        "Save an optimization's full setup to the Optimizer form without "
        "starting it, so the user can review it: strategy, dataset, window, "
        "search space, method, objective, cycles, costs and robustness tests "
        "(Hold-Out or rolling walk-forward, Trade Monte Carlo, Market Monte "
        "Carlo, intrabar). Call prepare_optimization first; then "
        "start_optimization runs it. It overwrites the single stored form: a "
        "test you leave out of robustness is switched off, but costs and the "
        "sub-settings of walk-forward and Trade Monte Carlo you leave out keep "
        "the stored values, so state them each time, capital_cfg above all "
        "(the app's defaults are zero cost). Rolling walk-forward and both "
        "Monte Carlos need a Pro or Elite plan. Works with the Optimizer "
        "screen closed. Returns the configuration as stored (method, metric, "
        "cycles, workers and RAM cap, window, range warnings, auxiliaries, "
        "robustness) and screen_updated, which says whether the screen shows it."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def configure_optimization(
    strategy_id: SavedStrategyId,
    dataset_id: Annotated[
        str, Field(description="Dataset id to optimize on, as list_backtest_datasets returns it.")
    ],
    method: Annotated[
        Literal[
            "Random",
            "Brute Force",
            "Sequential MC",
            "Sequential Jump",
        ],
        Field(
            description=(
                "Search method, one of the four the Optimizer screen offers: Random samples "
                "the space, Brute Force tries every combination, Sequential MC tunes one "
                "parameter at a time over several loops, Sequential Jump adds jumps out of "
                "local optima."
            )
        ),
    ] = "Random",
    cycles: Annotated[
        int | None,
        Field(
            description=(
                "The run's budget: combinations to test before it stops itself. Omit to keep "
                "the stored value. The sequential methods take theirs from sequential."
            )
        ),
    ] = None,
    workers: Annotated[
        int | None,
        Field(description="Parallel workers, 1 to 64. Omit to keep the user's setting (see get_optimizer_capacity)."),
    ] = None,
    metric: Annotated[
        Literal["profit", "winrate", "sharpe"],
        Field(
            description=(
                "Objective every candidate is ranked by, higher wins. Pair winrate or sharpe "
                "with a trades floor: two lucky trades can top either."
            )
        ),
    ] = "profit",
    parameter_ranges: Annotated[
        dict | None,
        Field(
            description=(
                "{name: {from, to, step, default, active, priority}} per parameter to search. A "
                "range is expanded by the TYPE of its default, and the strategy's base value "
                "stands in as the default: an integer base searches whole numbers only, whatever "
                "the step. A stop-loss range reaching 0 means no stop. Omit to use the "
                "strategy's saved ranges; parameters left out stay pinned at their base value."
            )
        ),
    ] = None,
    base_parameters: Annotated[
        dict | None,
        Field(
            description=(
                "{name: value} for every parameter, and the type each range expands by. Omit "
                "to use the strategy's saved base parameters."
            )
        ),
    ] = None,
    capital_cfg: Annotated[
        dict | None,
        Field(
            description=(
                f"Costs and sizing for the run: {_CAPITAL_KEYS}. Keys left out keep the stored "
                "form's values and unknown keys are dropped. Omit entirely to use the "
                "strategy's saved costs."
            )
        ),
    ] = None,
    robustness: Annotated[
        dict | None,
        Field(
            description=(
                "Tests to run; one left out is switched off. {walk_forward: {mode: 'holdout'|"
                "'rolling', split_pct, folds, train_pct, val_pct, metric, trigger_mode, "
                "trigger}, monte_carlo: {curves, modes: [...], mode_params: {mode: {param: "
                "value}}, trigger_mode, trigger}, intrabar: {enabled, intrabar_timeframe}, "
                "price_paths: true or {...}}. monte_carlo is the Trade Monte Carlo; its "
                "mode_params are fractions (block_size is a trade count): bootstrap.block_size, "
                "drop_pct.pct_min/pct_max, drop_best_trades.pct/jitter, "
                "drop_cluster.cluster_pct_min/cluster_pct_max, noise_injection.noise_pct, "
                "cost_degradation.max_cost_pct, time_slice.window_pct. trigger_mode "
                "'every_pass' measures every candidate and is the only one that makes the "
                "whole run comparable; 'new_best' measures only in-sample winners; 'cycles' a "
                "few. price_paths is the Market Monte Carlo: it runs alone (intrabar may stay) "
                "on the strategy's own parameters; set dd_limit_pct, max_breach_pct, "
                "min_profitable_pct and, for a strategy written by hand, luck.variants_tried "
                "(get_price_paths_catalog, then validate_price_paths). Enable intrabar for any "
                "strategy with a take-profit or stop-loss. Sub-fields left out of "
                "walk_forward and monte_carlo keep the stored form's values."
            )
        ),
    ] = None,
    start_time: Annotated[
        int | None,
        Field(description="Window start, epoch SECONDS (not milliseconds). Omit for the dataset's start."),
    ] = None,
    end_time: Annotated[
        int | None,
        Field(description="Window end, epoch SECONDS. Omit for the dataset's end."),
    ] = None,
    max_ram_pct: Annotated[
        int | None,
        Field(description="RAM cap for the run, 10 to 99 percent of the machine's memory. Omit to keep the user's."),
    ] = None,
    sequential: Annotated[
        dict | None,
        Field(
            description=(
                "Budget of the sequential methods, which ignore cycles. Sequential MC: "
                "{seq_mode: '1 vuelta'|'N vueltas'|'Hasta sin mejora', seq_loops (with 'N "
                "vueltas', 1-10000)}. Sequential Jump: {jump_size, jump_termination: "
                "'never'|'cycles'|'minutes', jump_cycles, jump_minutes}. Other methods ignore it."
            )
        ),
    ] = None,
    auxiliary_snapshot_ids: Annotated[
        dict | None,
        Field(
            description=(
                "{slot_name: dataset_id} for the auxiliary slots the strategy's code declares "
                "(prepare_optimization lists them and which are covered). Slot names come from "
                "the code. A declared slot without a dataset is refused, since every cycle would "
                "fail. Omit to use the strategy's saved auxiliaries."
            )
        ),
    ] = None,
) -> dict:
    return await optimizer_tools.configure_optimization(
        client,
        strategy_id,
        dataset_id,
        method,
        cycles,
        workers,
        metric,
        parameter_ranges,
        base_parameters,
        capital_cfg,
        robustness,
        start_time,
        end_time,
        max_ram_pct,
        sequential,
        auxiliary_snapshot_ids,
    )


@mcp.tool(
    name="start_optimization",
    title="Start the configured optimization",
    description=(
        "Start the optimization configure_optimization saved, through the "
        "app's backend: the Optimizer screen does not need to be open, and what "
        "runs is exactly the stored configuration. Do not call it after "
        "validate_finalist, which starts its own run. A "
        "configuration that cannot run is refused before anything starts, with "
        "every reason in the app's words (422), and a run that is active or "
        "still shutting down blocks a new one (409). Each start creates a new "
        "run, which saves its cycles and finishes by itself: poll "
        "get_optimization_status. Returns started, opt_id and the data window."
    ),
    annotations=_hints(read_only=False, destructive=False, idempotent=False, open_world=False),
)
async def start_optimization() -> dict:
    return await optimizer_tools.start_optimization(client)


@mcp.tool(
    name="get_optimization_status",
    title="Check an optimization's progress and whether it finished",
    description=(
        "Read an optimization's progress: cycles saved, best profit, and state, "
        "'running' while the engine reports it active and 'finished' once it "
        "does not. Use it to poll a run you started; for a finished run's "
        "totals use get_optimization_summary. An app restart also reads as "
        "finished, so confirm a fresh run with cycles_saved stable across two "
        "polls. When it finishes, next_step says how to pick the winner "
        "(shortlist with list_optimization_cycles, read get_cycle_robustness, "
        "then save_cycle_as_strategy), and a rolling run's rolling_check says "
        "whether it completed its folds."
    ),
    annotations=READ_ONLY,
)
async def get_optimization_status(
    opt_id: Annotated[
        int | None, Field(description="Run to read. Omit for the last run started from this server.")
    ] = None,
) -> dict:
    return await optimizer_tools.get_optimization_status(client, opt_id)


@mcp.tool(
    name="control_optimization",
    title="Pause, resume, stop or rescale the running optimization",
    description=(
        "Pause, resume or stop the running optimization, or change its number "
        "of workers; the Optimizer screen does not need to be open. Workers "
        "change only on a paused run: pause, scale, then resume. Stopping keeps "
        "the cycles already saved but cannot be undone, takes up to about 150 s "
        "to shut down, and no new run can start until it has. Returns the "
        "action, whether it was applied and the run's status."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def control_optimization(
    action: Annotated[
        Literal["pause", "resume", "stop", "scale"],
        Field(description="pause, resume, stop, or scale (which needs workers)."),
    ],
    workers: Annotated[
        int | None, Field(description="New worker count for 'scale', 1 to 64. Ignored otherwise.")
    ] = None,
) -> dict:
    return await optimizer_tools.control_optimization(client, action, workers)


_MC_MODES = (
    "shuffle, bootstrap, time_slice, drop_pct, drop_best_trades, drop_cluster, "
    "noise_injection, cost_degradation"
)


@mcp.tool(
    name="validate_finalist",
    title="Validate a finalist: rolling walk-forward, Monte Carlo and intrabar",
    description=(
        "Run the finalist robustness battery on a saved strategy with its "
        "parameters unchanged: rolling walk-forward folds (70% train, 30% "
        "validation), the harsh Trade Monte Carlo modes on every pass, and "
        "intrabar simulation, at the strategy's saved costs. The app has no "
        "separate validation runner, so this saves a one-combination "
        "optimization (Brute Force, 1 cycle, the first numeric parameter "
        "pinned to its own value) and starts it: it overwrites the Optimizer "
        "form and takes the app's single run slot, so do not call "
        "start_optimization after it. Poll get_optimization_status; when it "
        "finishes, confirm the folds exist with get_optimization_summary, read "
        "get_cycle_robustness, then attach_rolling_to_strategy. Needs a Pro or "
        "Elite plan. Returns the opt_id and the pinned parameter."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=False, open_world=False),
)
async def validate_finalist(
    strategy_id: SavedStrategyId,
    dataset_id: Annotated[
        str | None, Field(description="Dataset id to validate on. Omit for the strategy's saved dataset.")
    ] = None,
    folds: Annotated[int, Field(description="Rolling walk-forward folds, 2 or more.")] = 6,
    curves: Annotated[
        int, Field(description="Trade Monte Carlo simulations per mode, 1 or more.")
    ] = 500,
    monte_carlo_modes: Annotated[
        list[str] | None,
        Field(
            description=(
                "Trade Monte Carlo modes to run instead of the default drop_best_trades, "
                f"cost_degradation, time_slice and bootstrap. Any of: {_MC_MODES}."
            )
        ),
    ] = None,
    intrabar_timeframe: Annotated[
        str | None,
        Field(description="Intrabar timeframe (intrabar is always on). Omit for the app's default."),
    ] = None,
    workers: Annotated[
        int | None, Field(description="Override the user's worker count, 1 to 64.")
    ] = None,
    max_ram_pct: Annotated[
        int | None, Field(description="Override the user's RAM cap, 10 to 99 percent.")
    ] = None,
) -> dict:
    return await optimizer_tools.validate_finalist(
        client, strategy_id, dataset_id, folds, curves, monte_carlo_modes,
        intrabar_timeframe, workers, max_ram_pct,
    )


@mcp.tool(
    name="attach_rolling_to_strategy",
    title="Attach rolling walk-forward results to a saved strategy",
    description=(
        "Attach a rolling walk-forward run's folds to a saved strategy, so they "
        "appear in its robustness section next to Hold-Out and Monte Carlo "
        "(read it back with get_strategy_detail). It is the last step of "
        "finalist validation: validate_finalist, check the folds, then attach "
        "that opt_id here. For a run whose base was a template, with no saved "
        "strategy yet, use create_strategy_from_rolling instead. Confirm the "
        "run has folds first with get_optimization_summary: a run killed by "
        "lack of RAM reads finished with 0 folds and no error. It replaces any "
        "rolling result already attached, keeps Hold-Out and Monte Carlo, and "
        "does not check that the run was made on this strategy. Returns "
        "attached and the strategy's robustness tests."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=False),
)
async def attach_rolling_to_strategy(
    strategy_id: SavedStrategyId,
    opt_id: Annotated[
        int, Field(description="The rolling walk-forward run's opt_id, e.g. the one validate_finalist started.")
    ],
) -> dict:
    return await optimizer_tools.attach_rolling_to_strategy(client, strategy_id, opt_id)


# --------------------------------------------------------------------------
# Live trading — reads are open; mutations need MINDSTRAT_MCP_ALLOW_LIVE=1
# --------------------------------------------------------------------------


@mcp.tool(
    name="live_auth_status",
    title="Check live trading sign-in and whether live actions are enabled",
    description=(
        "Check live-trading access: whether the app is signed in, which "
        "account, when the session expires, and whether live actions (deploy, "
        "stop, resize, capital) are enabled on this server. Call it before any "
        "live action. Live tools act as the user signed in to the app; this "
        "server holds no credentials of its own, so with nobody signed in they "
        "cannot work. Returns signed_in, account, expires_at (epoch seconds) "
        "and mutations_enabled."
    ),
    annotations=READ_ONLY,
)
async def live_auth_status() -> dict:
    return await live_tools.live_auth_status(client)


@mcp.tool(
    name="list_live_strategies",
    title="List strategies trading in demo or live, with P&L and status",
    description=(
        "List every strategy deployed to demo or live, as MindStrat's cloud "
        "reports it: status, desired_state, display_status, feed status, "
        "trades, wins and losses, P&L, last error and current capital with its "
        "movements, the user's apart from the strategy's own. Use it to monitor "
        "deployments and find a live_strategy_id; for one strategy's trades or "
        "events use get_live_strategy. Report display_status: SAFE_MODE means "
        "it still runs but only exits go out and no new position opens "
        "(safe_mode_event says why); feed DISCONNECTED means no market data. "
        "No portfolio totals."
    ),
    annotations=READ_ONLY_CLOUD,
)
async def list_live_strategies(
    status: Annotated[
        str | None,
        Field(
            description=(
                "Only this status, any case, matched against status or display_status: "
                "PENDING, ASSIGNED, RUNNING, ERROR, STOPPED or SAFE_MODE. 'all' or omitted "
                "lists everything."
            )
        ),
    ] = None,
) -> dict:
    return await live_tools.list_live_strategies(client, status)


@mcp.tool(
    name="get_live_strategy",
    title="Read a deployed strategy's summary, trades, events or config",
    description=(
        "Inspect one deployed strategy by section. 'summary' gives its status "
        "row, available capital (current capital minus what the open position "
        "cost), counts and the latest trades and events; 'trades' and 'events' "
        "page through the full history; 'config' returns the deployed "
        "configuration, with the code replaced by its line count. Use "
        "list_live_strategies to find the id and to see every deployment at "
        "once."
    ),
    annotations=READ_ONLY_CLOUD,
)
async def get_live_strategy(
    live_strategy_id: LiveStrategyId,
    section: Annotated[
        Literal["summary", "trades", "events", "config"],
        Field(description="What to read: summary, trades, events or config."),
    ] = "summary",
    limit: Annotated[
        int | None,
        Field(
            description=(
                "Rows per page for trades and events (20 by default, 100 at most); for summary, "
                "how many recent trades and events to show (5 by default). Ignored for config."
            )
        ),
    ] = None,
    offset: Annotated[int, Field(description="Skip this many rows, for trades and events.")] = 0,
) -> dict:
    return await live_tools.get_live_strategy(client, live_strategy_id, section, limit, offset)


@mcp.tool(
    name="list_exchange_accounts",
    title="List connected exchange accounts (API keys masked)",
    description=(
        "List the exchange accounts connected in the app, with their API keys "
        "masked. Use it to pick the exchange_account_id that "
        "deploy_live_strategy needs for environment='live'. Accounts and keys "
        "are added and removed only in the app: this server can never create "
        "or delete them. Returns the accounts, each with its id and masked key."
    ),
    annotations=READ_ONLY_CLOUD,
)
async def list_exchange_accounts() -> dict:
    return await live_tools.list_exchange_accounts(client)


@mcp.tool(
    name="deploy_live_strategy",
    title="Deploy a strategy to demo or live trading, 24/7 in the cloud",
    description=(
        "Deploy a saved strategy to MindStrat's cloud to trade 24/7. "
        "environment='demo' simulates fills on live exchange prices and sends "
        "no orders; environment='live' trades real money on the user's "
        "exchange account, Binance spot or USDⓈ-M futures. Check "
        "live_auth_status first. The code is validated and the deploy refused "
        "on any violation. Costs are not taken from the strategy: pass "
        "capital_cfg, or it deploys with commission 0. Needs confirm=true and "
        "MINDSTRAT_MCP_ALLOW_LIVE=1 on this server, for demo too. Every call "
        "creates another deployment: to change a running one use "
        "update_live_order_size or the capital tools. It starts "
        "asynchronously, so poll list_live_strategies until RUNNING. Returns "
        "live_strategy_id and warnings (order size below the exchange minimum, "
        "an account and symbol another strategy already trades, shorts on "
        "spot): relay them to the user."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=False, open_world=True),
)
async def deploy_live_strategy(
    saved_strategy_id: SavedStrategyId,
    symbol: Annotated[str, Field(description="Symbol to trade, e.g. BTCUSDT.")],
    interval: Annotated[
        str,
        Field(description=f"Candle timeframe the strategy runs on, normally the one it was built for: {_TIMEFRAMES}."),
    ],
    environment: Annotated[
        Literal["demo", "live"],
        Field(
            description=(
                "'demo' simulates fills on live prices with no orders sent; 'live' trades real "
                "money and needs exchange_account_id."
            )
        ),
    ],
    exchange: Annotated[str, Field(description="Exchange: only 'binance' is accepted.")] = "binance",
    kind: Annotated[
        Literal["futures", "spot"], Field(description="Market: 'futures' or 'spot'.")
    ] = "futures",
    margin_type: Annotated[
        str | None,
        Field(description="Futures margin: 'usdm' (USDⓈ-M). COIN-M is refused. Ignored for spot."),
    ] = "usdm",
    exchange_slug: Annotated[
        str | None,
        Field(description="Advanced override, built from exchange, kind, margin and environment when omitted."),
    ] = None,
    exchange_account_id: Annotated[
        str | None,
        Field(description="Account to trade on, as list_exchange_accounts returns it. Required for 'live'."),
    ] = None,
    capital_cfg: Annotated[
        dict | None,
        Field(
            description=(
                "{initial_capital, order_size_mode: 'fixed_value'|'fixed_qty'|'percent_of_equity', "
                "order_size, commission (percent per side), commission_type: 'percent'|'fixed', "
                "slippage_bps}. Omitted, it deploys with 10000 capital, 1000 per order and zero "
                "costs; the strategy's saved costs are not used."
            )
        ),
    ] = None,
    auxiliary_datasets: Annotated[
        dict | None,
        Field(
            description=(
                "{slot_name: {symbol, interval}} for the auxiliary slots the code declares, at "
                "most 3, always read on the strategy's own market."
            )
        ),
    ] = None,
    strategy_name: Annotated[
        str | None,
        Field(description="Name shown in Live Trading. Defaults to 'Strategy #<saved_strategy_id>'."),
    ] = None,
    confirm: Confirm = False,
) -> dict:
    return await live_tools.deploy_live_strategy(
        client,
        saved_strategy_id,
        symbol,
        interval,
        environment,
        exchange,
        kind,
        margin_type,
        exchange_slug,
        exchange_account_id,
        capital_cfg,
        auxiliary_datasets,
        strategy_name,
        confirm,
    )


@mcp.tool(
    name="stop_live_strategy",
    title="Stop a deployed strategy (open positions stay open)",
    description=(
        "Stop a deployed strategy so it makes no more decisions. It does NOT "
        "close an open position: anything open stays open on the exchange and "
        "its take-profit and stop-loss are no longer watched, so tell the user "
        "to close it themselves; never report a stop as a position closed. To "
        "keep it running smaller, use update_live_order_size instead. The stop "
        "is asynchronous, about 10 to 25 s: poll list_live_strategies until "
        "status is STOPPED. Needs confirm=true and MINDSTRAT_MCP_ALLOW_LIVE=1. "
        "Returns live_strategy_id, the cloud's acknowledgement and a note."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=True),
)
async def stop_live_strategy(live_strategy_id: LiveStrategyId, confirm: Confirm = False) -> dict:
    return await live_tools.stop_live_strategy(client, live_strategy_id, confirm)


@mcp.tool(
    name="update_live_order_size",
    title="Change a deployed strategy's order size",
    description=(
        "Change the order size of a running deployed strategy without stopping "
        "it. The engine reads it within about 30 s and applies it from the next "
        "buy, including a pyramid leg added to the open trade; what was already "
        "bought does not change. To change its capital instead, use "
        "deposit_live_capital or withdraw_live_capital. Needs confirm=true and "
        "MINDSTRAT_MCP_ALLOW_LIVE=1. Reports whether a trade is open now."
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=True, open_world=True),
)
async def update_live_order_size(
    live_strategy_id: LiveStrategyId,
    order_size: Annotated[
        float,
        Field(
            description=(
                "New size, above 0, in the unit of the deployed order_size_mode (read it with "
                "get_live_strategy section='config'): currency per order for fixed_value, "
                "quantity for fixed_qty, percent (0-100) for percent_of_equity."
            )
        ),
    ],
    confirm: Confirm = False,
) -> dict:
    return await live_tools.update_live_order_size(client, live_strategy_id, order_size, confirm)


_CAPITAL_RULES = (
    "The capital is virtual, the strategy's own account: no money moves on the "
    "exchange. The engine reads it within about 30 s and it takes effect from the "
    "next buy. "
    "A retry is safe only with the same request_id: omit it and one is minted and "
    "returned; after a 5xx, a timeout or concurrent_change, retry with that same id, "
    "never a new one (any other error applied nothing). Errors carry a code: "
    "not_active, engine_not_ready, exceeds_available (with available_capital), "
    "no_capital, concurrent_change, request_id_reused. Needs confirm=true and "
    "MINDSTRAT_MCP_ALLOW_LIVE=1."
)

RequestId = Annotated[
    str | None,
    Field(
        description=(
            "Idempotency key, 1 to 128 characters. Omit on the first attempt and reuse the "
            "returned one to retry."
        )
    ),
]


@mcp.tool(
    name="deposit_live_capital",
    title="Add capital to a deployed strategy",
    description=(
        "Add to the capital of a running deployed strategy; to take capital out, "
        "use withdraw_live_capital. " + _CAPITAL_RULES
    ),
    annotations=_hints(read_only=False, destructive=False, idempotent=False, open_world=True),
)
async def deposit_live_capital(
    live_strategy_id: LiveStrategyId,
    amount: Annotated[
        float, Field(description="Amount to add, above 0, in the strategy's capital currency.")
    ],
    confirm: Confirm = False,
    request_id: RequestId = None,
) -> dict:
    return await live_tools.deposit_live_capital(client, live_strategy_id, amount, confirm, request_id)


@mcp.tool(
    name="withdraw_live_capital",
    title="Withdraw capital from a deployed strategy",
    description=(
        "Take capital out of a running deployed strategy, up to its available "
        "capital: current capital minus what the open position cost "
        "(get_live_strategy reports it). To add capital, use "
        "deposit_live_capital. " + _CAPITAL_RULES
    ),
    annotations=_hints(read_only=False, destructive=True, idempotent=False, open_world=True),
)
async def withdraw_live_capital(
    live_strategy_id: LiveStrategyId,
    amount: Annotated[
        float,
        Field(description="Amount to take out, above 0 and at most the available capital, in the strategy's currency."),
    ],
    confirm: Confirm = False,
    request_id: RequestId = None,
) -> dict:
    return await live_tools.withdraw_live_capital(client, live_strategy_id, amount, confirm, request_id)


def main() -> None:
    logger.info("Starting MindStrat MCP server (stdio)")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
