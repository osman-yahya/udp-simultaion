# helper/ — scenario playground

Small wrappers around `scripts/run_one.sh` for trying scenarios quickly (and for the demo, where
we are asked to change parameters and rerun). Runs go to `runs/helper/` (git-ignored).

| Tool | What it does |
|---|---|
| `try.sh ARQ [W] [opts]` | one run, then a readable summary (integrity, completion, goodput, retx, RTT, emulator actions) |
| `compare.sh [W] [opts]` | the same scenario with SW, GBN and SR, one table |
| `timeline.py RUN_DIR [N]` | merged sender / emulator / receiver timeline, colour-coded |
| `show.py RUN_DIR` | the summary of any existing run (also works on `runs/exp*/...`) |
| `presets/*.txt` | ready-made scenarios |

## Examples

```sh
helper/try.sh sr 16                               # baseline
helper/try.sh gbn 8 loss=0.1 seed=3               # 10 % DATA loss, seed 3
helper/try.sh sr 16 corrupt=0.05 timeline=30      # + first 30 timeline lines
helper/try.sh sw preset=rules_showcase timeline=60
helper/try.sh sr 64 preset=satellite              # long RTT, big window
helper/try.sh gbn 16 preset=lossy br=0            # pure RFC 6298 backoff (default br=1)
helper/compare.sh 16 loss=0.05                    # SW vs GBN vs SR
helper/compare.sh 8 preset=chaos seed=2

# Experiment 5 in one line each: aliasing makes the SHA-256 differ
helper/try.sh sr 5 k=3 preset=seqlimit_sr_k3      # MISMATCH
helper/try.sh sr 4 k=3 preset=seqlimit_sr_k3      # OK
helper/try.sh gbn 8 k=3 preset=seqlimit_gbn_k3    # MISMATCH
helper/try.sh gbn 7 k=3 preset=seqlimit_gbn_k3    # OK

helper/timeline.py runs/exp2/gbn_loss0.05_s1 40 --only TIMEOUT,RETX,DROP
helper/show.py runs/exp1/sr_w32
```

## try.sh options

`preset=NAME` (file in `presets/`), `scenario=PATH`, `loss=P` `ackloss=P` `corrupt=P` `dup=P`
`reorder=P` `delay=MS` `jitter=MS` `rate=BPS` `queue=N`, any scenario key (`delay_rev_ms=80`),
`k=N` `payload=N` `seed=N` `rto_min=MS` `rto_init=MS` `br=0|1`, `file=PATH`, `name=NAME`,
`timeline[=N]`.

## Presets

| Preset | Scenario |
|---|---|
| `ideal` | baseline link, no impairments (default) |
| `lossy` | 10 % DATA loss, 5 % ACK loss |
| `chaos` | 5 % of everything + 5 ms jitter |
| `satellite` | 250 ms each way, 25 ms jitter |
| `asymmetric` | 2 Mbit/s forward, 64 kbit/s + 10 % ACK loss reverse |
| `small_queue` | queue of 8 packets: large windows cause tail drops |
| `rules_showcase` | one of every rule action (lost START, lost/corrupted/duplicated DATA, late ACK, ACK burst) |
| `seqlimit_sr_k3`, `seqlimit_gbn_k3` | Experiment 5 failure construction for k = 3 |
