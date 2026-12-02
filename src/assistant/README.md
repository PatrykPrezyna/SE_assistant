# SE assistant

Local chat for a small engineering team. A new project starts with the context diagram, then stakeholder analysis, then system requirements. The assistant writes a standard SysML v2 model. [System Explorer](../../README.md) only draws that model.

![Repository architecture](architecture.png)

## Run

From the repository root, copy [`.env.example`](../../.env.example) to `.env` and set:

```
ASSISTANT_BASE_URL=https://parley.api.mit.edu/v1
ASSISTANT_API_KEY=
ASSISTANT_MODEL=claude-haiku-4-5
MODEL_FOLDER=c:\sources\SE_assistant\local-model
EXPLORER_URL=http://127.0.0.1:8202/
```

Put the key only in `.env`. That file is gitignored.

```
python -m assistant
```

Open http://127.0.0.1:8201/ . In another terminal, show the same folder:

```
python -m system_explorer local-model --port 8202 --no-open
```

**Open the diagram** on the chat page uses `EXPLORER_URL`. Any other OpenAI-compatible endpoint works with the same variables. A local model later is a different `ASSISTANT_BASE_URL` (for example `http://127.0.0.1:11434/v1`) and an empty key. Subscriptions that want an `api-key` header set `ASSISTANT_AUTH=api-key`.

## A session

A new folder starts with the context diagram: the system name, one line of purpose, and the people, external systems, and places that interact with it. After the team confirms the list, the assistant writes `process/context.yaml`, `context.sysml`, and `views/context.json`. It then collects stakeholders and at least one user need each. A person already on the boundary is reused. A category (`customer`, `internal`, `regulatory`, or `other`) is optional. After the team confirms that list, it writes `process/stakeholders.yaml`, `stakeholders.sysml`, `user_needs.sysml`, and `views/stakeholders.json`. The explorer opens that view on its own.

Text files (`.txt`, `.md`, `.csv`) dropped in the model folder are read. PDFs are listed and not parsed. An open `process/context_state.yaml` continues the context diagram. An open `process/state.yaml` continues stakeholder analysis. When that activity is finished, the opening offers System requirements: pick a need and write what the system shall do. An open `process/system_requirements_state.yaml` continues that activity and names the unmet rule.

One turn from the terminal, without the page:

```
python -m assistant say "We are at the beginning. The product is a portable infusion pump."
```

## Files in this folder

| File | Role |
| --- | --- |
| `server.py` | Local page on port 8201 |
| `agent.py` | Greeting, prompt, and tool loop |
| `provider.py` | Chat request to the configured model |
| `tools.py` | `context_check`, `context_apply`, `stakeholder_check`, `stakeholder_apply`, `system_requirements_check`, `system_requirements_apply` |
| `chat.html` | The page the team uses |
| `architecture.png` | The picture above |
| `architecture.svg` | The same drawing, for editing |
