---
description: Open the CAD4Ai sketch pad in the browser pane and give its address for a tablet
---
Open the CAD4Ai sketch pad now with mcp__Claude_Browser__preview_start, using the viewer URL from the "CAD4Ai 3D viewer: ..." line in your system prompt with `sketch` appended (e.g. http://127.0.0.1:10710/sketch). If that line is missing (the viewer server of this chat has not started yet), run `curl -s http://127.0.0.1:8766/api/ping` (the default port of `start-viewer.bat`) and use that server if it answers; otherwise say in one line that the viewer starts with the next prompt. If `<viewer URL>sketch` returns 404, the running server is older than the sketch pad: tell the user in one line that the viewer server needs a restart and offer to do it.

Then run `curl -s <viewer URL>api/lan` and reply with one line giving the full address for the tablet, `Na tabletu: <urls[0].viewer>sketch` (as a link). If it says `"lan": false` (or 404), say in one line that the server listens only on this PC and offer to turn on network mode (create `%USERPROFILE%\.CAD4Ai-lan` and restart the viewer server). Say nothing else.
