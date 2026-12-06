# Optional browser SSH terminal

This is a separate deployment component, not required to start Roost. The prebuilt WASM from the private deployment is intentionally excluded because it contained machine-specific strings.

1. Install the Go toolchain specified in `go.mod`, then run `./build.ps1` in PowerShell. The build uses `-trimpath`, copies the matching Go JS runtime, and supplies the xterm assets and license from the desktop source.
2. Copy `config.example.json` to `config.json` and set your Windows SSH account in `sshUser`. This configuration is visible to users of the terminal page; it must contain no passwords or private keys.
3. Provision `host-pins.json` as a JSON array of actual `SHA256:...` SSH host-key fingerprints verified through an independent trusted channel. Never disable host-key verification.
4. Configure an authenticated private-network HTTPS relay providing `/ssh-stream` and serving this directory. No relay credentials or machine settings are bundled. The SSH account's default working directory is used.

Do not publish `config.json`, `host-pins.json`, private keys or deployment output. The Go build and live SSH connection require a separately provisioned environment.
