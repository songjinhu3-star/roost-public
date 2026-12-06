$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$previousOS = $env:GOOS
$previousArch = $env:GOARCH
try {
    $goroot = (& go env GOROOT).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Install the Go version required by go.mod first.' }
    $env:GOOS = 'js'
    $env:GOARCH = 'wasm'
    # vendor/ contains browser JavaScript assets copied below.
    & go build -mod=readonly -trimpath -o client.wasm .
    if ($LASTEXITCODE -ne 0) { throw 'Go build failed.' }
    $runtime = Join-Path $goroot 'lib/wasm/wasm_exec.js'
    if (!(Test-Path -LiteralPath $runtime)) { $runtime = Join-Path $goroot 'misc/wasm/wasm_exec.js' }
    Copy-Item -LiteralPath $runtime -Destination wasm_exec.js
    Copy-Item -LiteralPath (Join-Path $goroot 'LICENSE') -Destination LICENSE-go.txt
    New-Item -ItemType Directory -Force -Path vendor | Out-Null
    foreach ($name in @('xterm.js', 'xterm.css', 'addon-fit.js', 'LICENSE')) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot "../../desktop-windows/terminal/vendor/$name") -Destination (Join-Path vendor $name)
    }
} finally {
    $env:GOOS = $previousOS
    $env:GOARCH = $previousArch
    Pop-Location
}
