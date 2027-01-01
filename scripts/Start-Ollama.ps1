# Start the user-requested portable local runtime. No global environment or startup changes.
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$exe=Join-Path $root 'runtime\ollama\ollama.exe'
if(-not (Test-Path -LiteralPath $exe)){ throw 'Portable Ollama not installed.' }
Push-Location -LiteralPath $root
try { $ram=python -B -c "from ops_atlas.rag import memory_available; print(memory_available() or 0)" } finally { Pop-Location }
if ([Int64]$ram -lt 2GB){ throw 'Less than 2 GiB available RAM. Defer until active workloads are closed by the user.' }
$client=[System.Net.Sockets.TcpClient]::new()
try {
  $client.Connect('127.0.0.1',11434)
  throw 'Port 11434 already occupied. Identify owner before starting a new server.'
} catch [System.Net.Sockets.SocketException] { } finally { $client.Dispose() }
$env:OLLAMA_NO_CLOUD='1'
$env:OLLAMA_HOST='127.0.0.1:11434'
$env:OLLAMA_MODELS=Join-Path $root 'runtime\models'
$env:OLLAMA_KEEP_ALIVE='0'
$env:OLLAMA_NUM_PARALLEL='1'
$env:OLLAMA_MAX_LOADED_MODELS='1'
& $exe serve
