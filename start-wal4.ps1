param([switch]$Resume)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
Start-Transcript -Path (Join-Path $PSScriptRoot 'work-wal4.log') -Append | Out-Null
try {
 docker build -f Dockerfile.wal4 -t one-nio-rocks-bench:wal4 .
 if($LASTEXITCODE -ne 0){throw 'WAL image build failed'}
 docker run --rm --memory=1g --memory-swap=1g --cpuset-cpus=2-5 --security-opt seccomp=unconfined -e BENCH_THREADS=4 -e BENCH_MULTI_SIZE=32 -e BENCH_MUTATION_RPS=100 -e BENCH_CACHE_BYTES=805306368 -e BENCH_WAL_ENABLED=true one-nio-rocks-bench:wal4 mutation-selftest /tmp/wal-selftest *> work-wal-selftest.log
 if($LASTEXITCODE -ne 0){throw 'WAL selftest failed'}
 if(!(Get-Content work-wal-selftest.log|Select-String '^MUTATION SELFTEST OK')){throw 'Selftest marker missing'}
 & "$PSScriptRoot/run-wal4.ps1" -Resume:$Resume
 'COMPLETE' | Set-Content work-wal4.state
} catch {
 $_ | Out-String | Add-Content work-wal4.error.log
 'FAILED' | Set-Content work-wal4.state
 throw
} finally { Stop-Transcript | Out-Null }
