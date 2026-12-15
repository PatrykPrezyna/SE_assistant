# SE assistant (AI chat)

The SE assistant is integrated into the System Explorer viewer as a chat panel. It guides teams through eight core activities, starting with a short description of the project and ending with the interfaces, then one optional activity, Benchmark competitive products. It generates SysML models. The list is in [docs/guided-activities.md](guided-activities.md).

**How it works:**
- Click the "Chat" button in the toolbar to open the assistant panel
- The panel slides in from the right, showing your conversation history
- When the assistant generates `.sysml` files, they appear in the viewer automatically
- The diagram grows during the conversation: each stakeholder, need, subsystem or other entry is written as soon as you confirm it, not at the end of the list
- In hosted mode, assistant-created files are committed and pushed to git (just like manual edits)

**Local use:**

Copy [`.env.example`](../.env.example) to `.env` (gitignored) and set
`ASSISTANT_BASE_URL`, `ASSISTANT_API_KEY`, and `ASSISTANT_MODEL`. Then run System Explorer normally:

```
system-explorer <folder>
```

The explorer reads `.env` from the current directory or from this repo's
root (editable install). Real environment variables win over the file.
On start it prints `SE assistant enabled: <base url> model <model>`;
then click **Chat** in the toolbar. If the settings are missing, the
panel shows "Assistant unavailable" and the explorer continues to work
normally.

**Hosted mode (Render):**

Add these environment variables to your `system-explorer` service (the main explorer, not a separate service):

```
ASSISTANT_BASE_URL=https://api.openai.com/v1   # or your provider
ASSISTANT_API_KEY=sk-...                        # sync: false in render.yaml
ASSISTANT_MODEL=gpt-4                           # or another model
```

The assistant is then available to everyone who signs in. Files it writes are committed as the signed-in user and pushed to the repo.

**Standalone assistant (optional):**

The standalone `python -m assistant` server is still available for local testing:

```
python -m assistant
```

It runs at http://127.0.0.1:8201/ and uses the same env vars. Standalone deployment to Render is documented in `render-assistant.yaml`, but the integrated assistant (above) is recommended for most users.

Behavior details are in [FEATURES.md](../FEATURES.md) under *SE assistant*.
