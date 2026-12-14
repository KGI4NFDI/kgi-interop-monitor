# kgi-interop-monitor status log

This branch holds the daily status log of the
[kgi-interop-monitor](https://github.com/KGI4NFDI/kgi-interop-monitor). Each run of
the check adds one file with what it measured at the SPARQL endpoints of the
KGI4NFDI registry.

- `runs/YYYY/MM/<start time>.json`: one run in the status format
- `index.json`: the list of runs, with start time and trigger
- `latest.json`: a copy of the newest run

The workflow [Status log](https://github.com/KGI4NFDI/kgi-interop-monitor/blob/main/.github/workflows/status-log.yml)
on `main` writes this branch. It runs the check on GitHub's runners and commits
each new run here. Nobody edits the files by hand.

The branch is append-only. It gets one commit per run and is never force-pushed.

The data is in the public domain under [CC0 1.0](LICENSE).
