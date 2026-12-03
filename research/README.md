# PayGraph research artifact

Everything needed to reproduce the numbers, tables and figures in `paper/paper.pdf`.
All experiments run locally on a laptop. The only network access is the one-time download of the
public datasets below, plus the optional test-network campaign.

## One command

```bash
./research/reproduce.sh        # downloads data if missing, runs E1-E10, rebuilds the paper
```

Approximate runtimes on a 10-core Apple Silicon laptop:

| Experiment | Script | Time |
|---|---|---|
| Fee replay and frontier | `exp_fee_replay.py`, `exp_fee_frontier.py` | 1 min |
| Coin selection vs Bitcoin Core | `exp_coinselect.py` | 4 min |
| Lightning routing on the real graph + ML re-ranker | `exp_ln_routing.py` | about 40 min |
| 3-year wallet simulation | `exp_longitudinal.py` | about 15 min (8 processes) |
| Scaling | `exp_scaling.py` | about 5 min |
| Weight sensitivity | `exp_sensitivity.py` | under 1 min |
| Synthetic suite with stronger baselines + ML | `exp_synthetic.py` | under 1 min |
| Test-network size validation (optional) | `testnet_campaign.py` | about 30 min |

Each script writes `research/results/<name>.json`. `make_figures.py` turns those files into the
tables and plot data the paper includes.

## Data provenance

| Data | Source | Licence | Local path |
|---|---|---|---|
| Block fee-rate history, about 72-block averages, Dec 2023 to Dec 2026 | mempool.space API `/api/v1/mining/blocks/fee-rates/3y`, via the public instance mempool.emzy.de | public API | `data/historical/fees/feerates_3y.json` |
| Per-block fee ranges, three 2,016-block windows | mempool.space API `/api/v1/blocks/{height}` (`research/fetch_blocks.py`) | public API | `data/historical/fees/blocks_*.json` |
| Lightning topology snapshot of 2023-07-16 | Valko & Marx Gomez, *Geolocated Lightning Network topology snapshots 2019-2023*, Harvard Dataverse, doi:10.7910/DVN/2OAVO6 (from lnresearch/topology) | MIT (per the dataset paper) | `data/historical/lightning/20230716.gml.geo` |
| Test-network transactions | Mutinynet signet, broadcast by `testnet_campaign.py` | n/a (test coins) | `research/results/testnet_campaign.jsonl` |

## Before publishing the artifact

1. Choose and add a `LICENSE` file. Without one, others may not legally reuse the code.
2. Push the repository to GitHub, then archive a release on Zenodo (GitHub integration) to get a
   DOI, and cite that DOI in the paper.
3. Do not commit `backend/.env`: it holds the test-network key. The large datasets
   (`data/historical/`) should be fetched by the scripts rather than committed.
