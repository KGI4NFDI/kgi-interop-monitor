# AGENTS.md - kgi-interop-monitor

## Project Overview

kgi-interop-monitor is a [nicescholia](https://github.com/WolfgangFahl/nicescholia)
based dashboard for the SPARQL endpoints of the
[KGI4NFDI](https://base4nfdi.de/projects/kgi4nfdi) registry. This repository
supplies the endpoint list.

- **GitHub**: https://github.com/KGI4NFDI/kgi-interop-monitor
- **Upstream**: [nicescholia](https://github.com/WolfgangFahl/nicescholia) - the
  dashboard, its widgets and its endpoint model all come from there
- **Upstream wiki**: https://wiki.bitplan.com/index.php/nicescholia
- **Agent rules**: `Agent/Guido/BITPlan` on BITPlan's media wiki; the
  conventions this project follows are under [Conventions](#conventions)

## Boot

Agents working in this repository perform the mandatory boot sequence of the
`Agents` page on BITPlan's media wiki: PLAN-AND-ASK, Document-First, DMAIC
histogram, English-only.

**PLAN-AND-ASK is not optional here.** The scope of this project is agreed with
the maintainers before code is written; an agent that produces features which
were not asked for has failed, however good the code is. Put the plan in an
issue, get it agreed, then implement.

## Scope

Reduced feature set, in nicescholia's style. Start from nicescholia's endpoint
dashboard columns and add nothing that has not been agreed. Anything else
belongs in an issue first.

## Provenance

Agent-written content that makes a claim - an issue comment, a measurement, a
design note - carries the BITPlan provenance markers:

| marker | meaning |
|--------|---------|
| `✍️🤖 Agent/<name>` | written by the agent |
| `🗣️ <human> → 🤖 Agent/<name>` | said by the human, transcribed by the agent |
| `👁️🧑 <human> ✓` | read and approved by the human before posting |

Generated code is reviewed before it is merged; the `👁️🧑 ✓` marker is what
says a human stood behind it.

## Commands

| Command | Purpose |
|---------|---------|
| `scripts/install` | pip install . |
| `scripts/test` | run the unittest suite |
| `scripts/blackisort` | format code with isort + black - always before commit |
| `scripts/doc` | build API documentation |
| `scripts/release` | build and deploy the documentation, then commit and push |

## Project Structure

| Path | Purpose |
|------|---------|
| `src/kgi_interop_monitor/nicekgi.py` | `KgiWebserver` / `KgiSolution` / `KgiEndpointDashboard` / `Endpoints` - the NiceGUI page, its Consortium column and the endpoint list |
| `src/kgi_interop_monitor/kgs.py` | `KnowledgeGraph` / `KnowledgeGraphs` - the model of the registry snapshot |
| `src/kgi_interop_monitor/resources/knowledge_graphs.yaml` | the registry snapshot: service IRI, name, consortium, website and endpoint per knowledge graph, plus the interim `endpoint_url` where the registered endpoint is a query web page |
| `src/kgi_interop_monitor/endpoint_urls.py` | behind `scripts/endpoint_urls`: finds the SPARQL protocol URL of a registered query web page and keeps `endpoint_url` only until the registered value answers |
| `src/kgi_interop_monitor/registration.py` | `RegistrationForm` - the registry's data contribution form filled with a record's registered values, as a link to a new GitHub issue |
| `src/kgi_interop_monitor/status_format.py` | `StatusFormat` - checks a status file against the format, offline |
| `src/kgi_interop_monitor/status_log.py` | `check` / `to_document` / `short_error` - the daily status log of #45: `--check` measures the endpoints and saves one file per run in the status format, with `index.json` and `latest.json` |
| `src/kgi_interop_monitor/mcp_server.py` | `create` / `mount` - the read-only MCP server of #78 at `/mcp`: `get_latest_run` (federation as a compact matrix) and `list_runs`, over the runs in `--status-dir` |
| `.github/workflows/status-log.yml` | runs `--check` at 03:17 and 11:17 UTC and commits each run to the orphan branch `results`; `main` never gets data |
| `src/kgi_interop_monitor/resources/status/example.json` | an example status file with invented services |
| `src/kgi_interop_monitor/cmd.py` | `KgiCmd` command line entry point |
| `src/kgi_interop_monitor/__init__.py` | `__version__` - single source of the version |
| `tests/` | unittest based tests (`ngwidgets.webserver_test.WebserverTest`) |
| `.github/ISSUE_TEMPLATE/`, `.github/pull_request_template.md` | issue (standard, bugfix, epic) and pull request templates, adapted from MaRDI4NFDI's; every issue states acceptance criteria; every pull request says which issue it closes and its review tier, and only a high-tier one needs a reviewer |

`Endpoints.get_endpoints` is the whole customization surface: one
`lodstorage.query.Endpoint` per registry record whose endpoint value is a URL,
keyed by registry id and sorted by consortium.

## Conventions

- Build backend: **hatchling**; version lives in `src/kgi_interop_monitor/__init__.py` (`__version__`)
- Tests: **unittest** with `ngwidgets.webserver_test.WebserverTest`; no pytest
  fixtures, no conftest.py
- Formatting: black (88 cols) + isort via `scripts/blackisort`; no ruff/flake8/mypy
- Docstrings: Google style; module headers with creation date and `@author`
- Type hints on all public signatures; `Optional[X]` not `X | None`
- Named return variables; top-level imports only
- Dependencies: the nicescholia / ngwidgets / pyLoDStorage ecosystem - justify any
  new dependency. Prefer using what nicescholia already provides over
  reimplementing it here.
