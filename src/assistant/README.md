# SE assistant

Local chat for a small engineering team. A new project starts with the stakeholders and walks seven activities in the order of the INCOSE handbook: the stakeholders, the system context, operational scenarios, stakeholder needs, system requirements, the decomposition, and the interfaces. The assistant writes a standard SysML v2 model. [System Explorer](../../README.md) only draws that model.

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

A new folder starts with the stakeholders: the system name and who has a stake in it. After the team confirms the list, the assistant writes `process/stakeholders.yaml`, `stakeholders.sysml`, and `views/stakeholders.json`, and offers the system context. Each later activity works the same way: the team confirms a list, the assistant writes the register, the SysML, and the view, and offers the next activity when this one is done. The order and the files are in [FEATURES.md](../../FEATURES.md) under *Guided activities*.

Text files (`.txt`, `.md`, `.csv`) dropped in the model folder are read. PDFs are listed and not parsed. The activities are walked in order, and the first one that is not done is the current one. An open state file under `process/` continues that activity and names the unmet rule. When the current activity has not started, the opening offers it.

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
| `activities.py` | The seven guided activities in order: script, tools, files, view, prompt rules, and the sentence that offers each |
| `tools.py` | A check tool and an apply tool per activity (`stakeholder_`, `context_`, `scenarios_`, `needs_`, `system_requirements_`, `decomposition_`, `interfaces_`), `add_model_element`, `edit_activity` |
| `chat.html` | The page the team uses |
| `architecture.png` | The picture above |
| `architecture.svg` | The same drawing, for editing |
