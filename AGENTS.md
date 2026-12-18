# Working on Skydive Handoff

Keep the MCP entry point in scripts/bridge.py. The launcher targets one signed
application, the receipt panel accepts data only, and setup.py installs local
copies without editing clients. Never ship credentials, customer tasks, binaries
or screenshots. No global input injection or silent approval. A missing receipt
is not a reason to send the task again.

Use python3 -m unittest discover -s tests for offline tests. Build the Swift
helpers with python3 setup.py build on macOS. A real desktop run requires the
owner's consent, a visible unlocked desktop and an available Skydive account.
