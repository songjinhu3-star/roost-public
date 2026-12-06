# Local setup and publication preparation

Use the root README to install Python dependencies and start the application. Install Node.js and the Pi coding-agent CLI separately. Set `ROOST_PI_NODE` to the absolute Node executable path and `ROOST_PI_CLI` to the absolute `@earendil-works/pi-coding-agent/dist/bundle/cli.js` path in your own installation. These values are operator configuration, not request input. Authentication is local and must never be committed. The fallback locations are `tools/node.exe` and `tools/pi/node_modules/...` relative to this repository; those tools are not bundled.

The original private repository and its history are preserved separately. This snapshot excludes old Git history and local deployment identities. Do not commit `.env`, Pi auth files, databases, uploaded material, generated outputs, SSH private keys, or real host configuration. Review screenshots and sample documents separately before adding them.

Third-party notices do not license original project code; see LICENSE_STATUS.md.

## Optional execution backends

- The browser SSH component is source-only; see [its build and configuration instructions](deploy/device-terminal/README.md).
- Core WASM evaluation requires a separately provisioned trusted Python interpreter with the pinned `wasmtime==51.0.0`. Set `ROOST_WASMTIME_PYTHON` to its absolute path. No installation or fallback to host execution happens on demand.
- For a source checkout's WSL workbench bridge, a local operator must explicitly set `ROOST_WORKBENCH_SCRIPT` to the absolute path of `app/workbench_runner.py` in this checkout. The WSL Ubuntu/rootless Podman environment and image approval still must be provisioned; setting the path alone does not approve an image. Existing packaged installation handling remains. Guest code cannot set this approval.
