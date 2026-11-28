---
description: Open the CAD4Ai construction canvas (konstrukční plátno) in the browser pane and give its address for a tablet
---
Open the CAD4Ai construction canvas now with mcp__Claude_Browser__preview_start, using the viewer URL from the "CAD4Ai 3D viewer: ..." line in your system prompt with `canvas` appended (e.g. http://127.0.0.1:10710/canvas). If that line is missing, run `curl -s http://127.0.0.1:10723/api/ping` and use that server if it answers. If `<viewer URL>canvas` returns 404, the running server is older than the canvas: tell the user in one line that the viewer server needs a restart and offer to do it.

Then run `curl -s <viewer URL>api/lan` and reply with one line giving the full address for other devices on the same network: `Na tabletu: <urls[0].canvas>` (as a link; add the other urls[].canvas if there are more). If it says `"lan": false` (or 404), say in one line that the server listens only on this PC and offer to turn on network mode (create `%USERPROFILE%\.CAD4Ai-lan` and restart the viewer server). Say nothing else.
