# kgi-interop-monitor

[![Github Actions Build](https://github.com/KGI4NFDI/kgi-interop-monitor/actions/workflows/build.yml/badge.svg)](https://github.com/KGI4NFDI/kgi-interop-monitor/actions/workflows/build.yml)
[![GitHub issues](https://img.shields.io/github/issues/KGI4NFDI/kgi-interop-monitor.svg)](https://github.com/KGI4NFDI/kgi-interop-monitor/issues)
[![GitHub closed issues](https://img.shields.io/github/issues-closed/KGI4NFDI/kgi-interop-monitor.svg)](https://github.com/KGI4NFDI/kgi-interop-monitor/issues/?q=is%3Aissue+is%3Aclosed)
[![API Docs](https://img.shields.io/badge/API-Documentation-blue)](https://KGI4NFDI.github.io/kgi-interop-monitor/)
[![License](https://img.shields.io/github/license/KGI4NFDI/kgi-interop-monitor.svg)](https://opensource.org/licenses/MIT)

A [nicescholia](https://github.com/WolfgangFahl/nicescholia) dashboard for the knowledge
graphs of the [KGI4NFDI](https://base4nfdi.de/projects/kgi4nfdi) registry: their
registry metadata, with a link to update it, and the state of their SPARQL endpoints.

## Run locally

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
scripts/install
kgi-interop-monitor -s            # http://localhost:9001
```

## Run with Docker

```bash
docker build -t kgi-interop-monitor .
docker run --rm -p 9001:9001 -v kgi-states:/home/kgi/.nicescholia kgi-interop-monitor
```

The volume keeps the measured states across restarts.

## Connect an AI assistant

The monitor has a read-only [MCP](https://modelcontextprotocol.io) server at `/mcp`.
`get_latest_run` returns the latest saved run of the status folder (`--status-dir`),
`list_runs` the saved runs. No login is needed.
`/llms.txt`, linked in the head of every page, points agents that visit the
site to it.

- Claude app: Settings → Connectors → Add custom connector, with the URL
  `https://monitor.dev.kgi.services.base4nfdi.de/mcp`
- Claude Code:
  `claude mcp add --transport http kgi-monitor https://monitor.dev.kgi.services.base4nfdi.de/mcp`

## Tests

```bash
scripts/test
```

## License

MIT
