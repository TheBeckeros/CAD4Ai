"""SolidCraft bridge: a .cad4ai model shown in SolidCraft (plan docs/design/2026-12-12-solidcraft-most.md).

    writer.py   .cad4ai -> SolidCraft design files (no SolidCraft needed)
    client.py   one connection to SolidCraft through its own `solidcraft-cli mcp --structured`
    bridge.py   show / sync a model in the running app, read notes and the selection back, serve the plugin's requests
"""
