# Roost

A personal agent workspace for conversations, bot teams, tools, and persistent work.

Roost brings agent conversations, task delegation, files, terminals, and personal apps into one interface. It focuses on carrying work across turns: remembering context, asking for decisions, recovering saved progress, and keeping generated artifacts connected to the request.

**한국어:** 에이전트 대화·봇 팀·작업 파일·터미널을 한곳에서 관리하는 개인 작업 공간입니다. 강의 여백과는 별도로 실행되며, 필요할 때 학습 서비스에 연결합니다.

## What is implemented

| Area | Capabilities |
| --- | --- |
| Bot teams | Saved bot profiles, group membership, delegated tasks, temporary subagents, and optional follow-up review |
| Durable work | SQLite-backed requests, checkpoints, user-question handling, queued work, and artifact revision references |
| Bot memory and schedules | Per-bot notes and daily tasks using the ordinary run queue; saved schedule times use Korea Standard Time |
| Personal Space | Registrations for HTML apps, bots, and HTTPS web apps, with persistent navigation |
| Work tools | Files, document generation, data tools, and terminal interfaces; individual backends have their own setup requirements |
| Learning integration | Connects to the separately running Lecture Margin service for course materials and learning tasks |

Delegation gathers member responses for a coordinator to synthesize. It does not guarantee that a team's conclusions are correct. Browser-panel tools request navigation or opening a page; they do not by themselves read external page contents or confirm that navigation completed.

## Architecture

- [Agent sessions](app/agent_session.py): conversation capabilities, saved checkpoints, and user decisions.
- [Bot runtime](app/bot_runtime.py): persistent assignments, bot memory, delegation, and review.
- [Daily schedules](app/bot_schedule.py): scheduled tasks backed by the run queue.
- [Personal Space](app/personal_space.py): app registration and bot configuration.
- [Harness catalog](app/harness_catalog.json): selectable orchestration and workflow capabilities.
- [Classroom bridge](app/classroom_bridge.py): HTTP transport to Lecture Margin.
- [Terminal interfaces](app/workspace_terminals.py): project terminal tabs and Windows worker integration.

The backend uses Python, FastAPI, and SQLite. The interface uses JavaScript/CSS, with TypeScript extensions connecting tools to the Pi runtime. Windows desktop sources are in [desktop-windows](desktop-windows/).

## Run from source

Use Python 3.12 and an installed, authenticated Pi runtime. This repository is not a bundled model service.

From the repository root in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Open **http://127.0.0.1:8765**. The server must remain running.

Set these environment variables before starting when the Pi runtime is outside the source defaults:

| Variable | Purpose |
| --- | --- |
| `ROOST_PI_NODE` | Path to the Node executable used for Pi |
| `ROOST_PI_CLI` | Path to the installed Pi CLI entry point |
| `ROOST_DATA_DIR` | Override the source checkout's default `roost-data` directory |
| `CLASSROOM_PORT` | Lecture Margin port; default `8766` |
| `CLASSROOM_BRIDGE_DIR` | Override the shared local bridge-key directory |

Provider login must be configured on the server PC. Optional CSV/Excel dependencies are listed in [requirements-data.txt](requirements-data.txt). Packaged Windows builds use a separate user-data location; see the entry point and desktop packaging sources before moving data.

## Relationship to Lecture Margin

[Lecture Margin / 강의 여백](https://github.com/songjinhu3-star/lecture-notes-public) is a separate application for course materials, annotations, summaries, and exercises. The projects share development history and some code, but have separate entry points and data stores.

Roost runs on port 8765; Lecture Margin runs on port 8766. The bridge uses a local verification key, normally under `~/.local/share/roost-classroom/key`. Roost's ordinary conversations and workspace can open while the classroom service is unavailable; classroom tools require that service.

## Development and verification

```powershell
.\.venv\Scripts\python.exe -m pytest tests
```

The test sources include conversation restart, workflow continuation, personal-space behavior, service boundaries, and workspace lifecycle cases. Tests with mocked model responses do not establish live model quality or every desktop integration.

For Windows builds, inspect [desktop-windows/build.ps1](desktop-windows/build.ps1) and the [desktop sources](desktop-windows/). Deployment and terminal configurations are described in [deploy/README.md](deploy/README.md).

## Scope

This is a personal application under active development. It depends on separately installed runtimes and provider authentication; Windows-specific integrations require Windows. Included libraries and assets retain their own attribution and licenses. Source availability does not imply that runtime data, credentials, or a ready-to-use hosted deployment are included.

## Publication preparation

This repository is a sanitized source snapshot with fresh history. See [SETUP_NOTES.md](SETUP_NOTES.md) for local runtime configuration and optional components, [third-party notices](THIRD_PARTY_NOTICES.md), and [license status](LICENSE_STATUS.md). User data, credentials, and machine-specific deployment configuration are not included.
