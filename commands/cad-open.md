---
description: Open the CAD4Ai 3D viewer in the browser pane and give its address for a tablet
---
Open the CAD4Ai 3D viewer now with mcp__Claude_Browser__preview_start, using the URL from the "CAD4Ai 3D viewer: ..." line in your system prompt. If that line is missing, run `curl -s http://127.0.0.1:10723/api/ping` and use that URL if it answers.

Then run `curl -s <viewer URL>api/lan` and reply with one line giving the full address for other devices on the same network: `Na tabletu: <urls[0].viewer>` (as a link; add the other urls[].viewer if there are more). If it says `"lan": false` (or 404), say in one line that the server listens only on this PC and offer to turn on network mode (create `%USERPROFILE%\.CAD4Ai-lan` and restart the viewer server). Say nothing else.
