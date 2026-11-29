# AI usage

Tool: **Claude Code** (Anthropic), used from the terminal/IDE.

The design decisions (packet format, START/START_ACK handshake, absolute-vs-wire sequence-number
mapping rules, RFC 6298 parameters, emulator stage order, log format, metric definitions) were
fixed by the team in a written specification before implementation. Claude Code was then used to:

* write the C implementation of the sender, receiver and emulator and the shared code
  (CRC-32, packet codec, sequence-number helpers, RTO estimator, logging, PRNG) from that
  specification;
* write the unit tests (`tests/unit_tests.c`) and end-to-end tests (`tests/integration.sh`);
* write the run/experiment scripts (`scripts/`, `experiments/`) and the analysis scripts
  (`analysis/metrics.py`, `analysis/aggregate.py`);
* debug timing: it found that macOS coalesces `pselect()` timeouts by up to ~5 ms, which inflated
  the measured RTT, and added the emulator's `--spin-us` option and sleep slicing on macOS;
* identify the RTO backoff behaviour of GBN under heavy loss (pure RFC 6298 + Karn) and the
  receiver idle-timeout / `rto_max` mismatch; after the team's decision, `--backoff-reset 1` and a
  150 s idle timeout became the defaults and the pure-RFC runs were kept for comparison;
* notice runs affected by the laptop going to sleep (from the emulator's `late_us`) and rerun them;
* draft the README, `docs/PROTOCOL.md`, `docs/LOGFORMAT.md`, the state-machine sources in
  `docs/fsm/`, the `helper/` playground, the animated `docs/explainer.html` and the written
  `docs/overview.html`.

Tool: **Google Antigravity (Gemini)**, used by the teammate owning experiments analysis and the report to:

* implement the theoretical model verification script (`analysis/theory.py`);
* build the `matplotlib` plotting & FSM diagram pipeline (`analysis/plot_all.py`, `analysis/plot_fsm.py`) generating all experiment figures and clean state-machine diagrams from the logs, CSVs, and FSM definitions;
* structure and draft the English Technical Report (`report/report.pdf`, Overleaf-ready `report/report.tex`), standalone Protocol Specification (`report/protocol_spec.pdf`, `report/protocol_spec.tex`), and Turkish live demo & submission guide (`docs/DEMO_GUIDE.md`), and update `README.md` / `AI_USAGE.md`.

Every result in the report was produced by running the code and scripts in this repository;
the team reviewed the code, the derivations and the measurements and is responsible for them.
