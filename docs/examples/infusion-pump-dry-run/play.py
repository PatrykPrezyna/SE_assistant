"""Play scripted human lines against the SE assistant, one turn each.

    python play.py <model-folder> <lines.json> <transcript.json>

`lines.json` is a JSON list of the messages the human types. Each line is
one call of `assistant.agent.run_turn`, the same function the explorer's
chat panel calls, against the model configured in `.env`
(ASSISTANT_BASE_URL, ASSISTANT_MODEL, ASSISTANT_API_KEY). The tools write
into <model-folder>.

The transcript is a JSON list of {"role", "content"} turns. When the file
exists, the lines continue that conversation. As in the chat panel, the
tool notes of a turn are appended to that assistant turn, in brackets, so
the next turn sees which tools ran.

The opening message is not part of the transcript: it is computed from
the model folder and printed first.
"""

import json
import sys
from pathlib import Path

from assistant import agent
from assistant.config import load_settings


def main(folder, lines_file, transcript_file):
    settings = load_settings(overrides={"model_folder": str(folder)})
    settings.project_name = "InfusionPump"
    messages = []
    if transcript_file.is_file():
        messages = json.loads(transcript_file.read_text(encoding="utf-8"))
    print("OPENING:", agent.opening_text(settings.model_folder, settings.methodology))
    print("SUGGESTIONS:", agent.suggestions(settings.model_folder))
    for line in json.loads(lines_file.read_text(encoding="utf-8")):
        messages.append({"role": "user", "content": line})
        messages, notes, view = agent.run_turn(messages, settings)
        print("\n=== HUMAN:", line)
        print("--- ASSISTANT:", messages[-1]["content"])
        print("--- notes:", notes, "| view:", view or "-")
        if notes:
            messages[-1]["content"] += "\n" + "\n".join(f"({note})" for note in notes)
        # Save after every turn, so a failed call keeps the turns before it.
        transcript_file.write_text(json.dumps(messages, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
