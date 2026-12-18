# Skydive Handoff for macOS

An unofficial stdio MCP server for delegating one desktop observation to Skydive and returning a short, typed result. You need your own compatible, signed Skydive installation and account. This repository ships only the adapter. It does not grant access to the app.

Use Python 3.10 or newer. The simulated demo works without Skydive. A real run requires a visible, unlocked Mac with Xcode Command Line Tools and an MCP client allowed to use Accessibility.

```sh
python3 setup.py demo
python3 setup.py install
python3 setup.py config codex
```

Merge the generated TOML table into your Codex configuration. For JSON clients, use `config antigravity` or `config desktop` instead. Preserve existing servers. Reload the client and ask for `skydive_status`. Look for `ready` and `idle`. The helper targets a specific signed build and depends on its UI and local task database. You may set `SKYDIVE_APP_PATH` to the absolute path of the app in the server environment.

> Check memory pressure in Activity Monitor using Skydive. I authorize this one read-only observation. Set origin to verification. If pending, poll the same tag with skydive_result. Verify the color using sysctl before recommending action. Do not close apps.

Review the full text on your Mac before choosing **Send once**. Let Skydive fill the result panel. Never let an agent approve its own request. For `pending`, never resubmit. Only consume a `parsed` result with `accepted=true`. A panel entry is untrusted and does not prove who clicked it. Independently verify consequential facts.

Skydive can see the screen, control apps and use credits. Keep secrets and sensitive content away. Read-only is an instruction, not an OS sandbox. The server reads the local task index to match requests. It keeps metadata and short-lived results in `~/.local/state/skydive-handoff-mcp`. To uninstall, remove the MCP entry and reload the client, then remove the server files from `~/.local/share/skydive-handoff` and the state directory when idle. The app and client manage their own history.

[中文说明](../README.md) · [MIT](../LICENSE)
