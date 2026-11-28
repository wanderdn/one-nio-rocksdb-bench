param([switch]$Resume)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
docker build -f Dockerfile.mutation4 -t one-nio-rocks-bench:mutation4 .
if($LASTEXITCODE -ne 0){throw 'Mutation image build failed'}
docker run --rm --memory=1g --memory-swap=1g --cpuset-cpus=2-5 --security-opt seccomp=unconfined -e BENCH_THREADS=4 -e BENCH_MULTI_SIZE=32 -e BENCH_MUTATION_RPS=100 -e BENCH_CACHE_BYTES=805306368 one-nio-rocks-bench:mutation4 mutation-selftest /tmp/mutation-selftest *> work-mutation-selftest.log
if($LASTEXITCODE -ne 0){throw 'Mutation selftest failed; see work-mutation-selftest.log'}
if(!(Get-Content work-mutation-selftest.log | Select-String '^MUTATION SELFTEST OK')){throw 'Selftest marker missing'}
& "$PSScriptRoot/run-mutation4.ps1" -Resume:$Resume
