# Claude knows which model was opened

**Intent.** After Open (or a tab / variant switch) in the viewer, Claude knows which model to work on and
where changes go, without the user typing it.

**Behaviour.** The next message the user sends carries, unseen, the model path, the script that builds it and
the folder. Sent once per opening. Changes go into the original files. A model without a script: a copy of the
original is kept as `<name>.orig.<ext>`, a new `<name>.py` imports it and exports to the original file name.

**Non-goals.** No chat message at the moment of opening, no version bump or release.

## Approaches
- **A (chosen): attached to the next message.** No extra turn or tokens; nothing visible in the chat.
- B: a chat message right after Open. Visible, but every opening costs a turn.
- C: a command Claude runs on request. Simplest, not automatic.

## Parts
- `viewer/server.py`: openings made by a person (the file dialog; `/api/open` with a browser `Origin`) are
  written to `<data>/opened.json` as `{id, path, script?}`. curl and scripts do not count.
- `hooks/register.tsx`: `prompt.submit` reads it and adds a `context` entry when the id is new.
