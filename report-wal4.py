import json, statistics as st
from pathlib import Path
root=Path(__file__).resolve().parent
folder=root/'results/wal4'
plan=json.loads((folder/'plan.json').read_text(encoding='utf-8-sig'))
rows=json.loads((folder/'summary.json').read_text())
assert len(rows)==len(plan)==30
indexed={r['label']:r for r in rows}
for p in plan:
 r=indexed[p['label']]
 assert r['gets']==5000000
 assert r['mutationMetrics']['phase']==1 and r['mutationMetrics']['completed']>0
 assert r['mutationMetrics']['verifiedKeys']>0
 assert r['nativeTickers'].get('rocksdb.wal.bytes',0)>0, 'No WAL bytes recorded'
 assert r['nativeTickers'].get('rocksdb.write.wal',0)>=r['mutationMetrics']['completed'], 'WAL writes missing'
 config=json.loads((folder/(p['label']+'.measurement.container.json')).read_text(encoding='utf-8-sig'))[0]
 host=config['HostConfig']
 assert host['Memory']==host['MemorySwap']==p['memoryGiB']*2**30
 assert host['CpusetCpus']=='2-5'
 env=dict(e.split('=',1) for e in config['Config']['Env'] if '=' in e)
 assert int(env['BENCH_CACHE_BYTES'])==p['cacheBytes']
 assert env['BENCH_MUTATION_RPS']=='100'
 assert env['BENCH_WAL_ENABLED']=='true'
 assert env['BENCH_THREADS']=='4' and env['BENCH_MULTI_SIZE']=='32'
 safe={'HostConfig':{k:host[k] for k in ('Memory','MemorySwap','CpusetCpus')},'Config':{'Image':config['Config']['Image'],'Env':[e for e in config['Config']['Env'] if e.startswith(('BENCH_','LD_PRELOAD='))]}}
 (folder/(p['label']+'.resources.json')).write_text(json.dumps(safe,indent=2)+'\n')
 r.update({k:p[k] for k in ('round','memoryGiB','api')})
assert len({r['checksum'] for r in rows})==1, 'Canonical checksums differ'
previous=(root/'WAL4.md').read_text(encoding='utf-8-sig')
interpretation='\n## Интерпретация\n'+previous.split('\n## Интерпретация\n',1)[1] if '\n## Интерпретация\n' in previous else ''
report=(root/'WAL4.md').read_text(encoding='utf-8-sig').split('## Результаты')[0].rstrip()+'\n'
report=report.replace('Статус: исходники, запуск и отчёт подготовлены.', 'Статус: все 30 замеров завершены и проверены. Первоначальная подготовка: исходники, запуск и отчёт подготовлены.')
report+='\n## Результаты\n\nCPU 100% означает одно занятое ядро; максимум четырёх CPU — 400%. CV — выборочное стандартное отклонение GET/с, делённое на среднее. Перцентили ниже — медианы перцентилей отдельных прогонов, не перцентили объединённой выборки.\n\n'
report+='| API | Память, ГиБ | GET/с, медиана | min–max | CV, % | CPU, % (медиана) | Пакет p50 / p95 / p99, мс |\n|---|---:|---:|---:|---:|---:|---:|\n'
groups={}
for api in ('get','multi','multi-no-uring'):
 for mem in (1,2):
  g=[r for r in rows if r['api']==api and r['memoryGiB']==mem]; assert len(g)==5
  groups[api,mem]=g
  speeds=[r['getsPerSecond'] for r in g]
  median=lambda k: st.median(r[k] for r in g)
  report+=f"| {api} | {mem} | {st.median(speeds):.0f} | {min(speeds):.0f}–{max(speeds):.0f} | {100*st.stdev(speeds)/st.mean(speeds):.2f} | {median('cpuPctOneCore'):.2f} | {median('batchP50Ms'):.3f} / {median('batchP95Ms'):.3f} / {median('batchP99Ms'):.3f} |\n"
report+='\n## Эффект увеличения памяти\n\nОтношение медиан throughput и диапазон отношений парных прогонов одного раунда:\n\n'
for api in ('get','multi','multi-no-uring'):
 a=groups[api,1]; b=groups[api,2]
 ratio=st.median(r['getsPerSecond'] for r in b)/st.median(r['getsPerSecond'] for r in a)
 pairs=[next(r['getsPerSecond'] for r in b if r['round']==i)/next(r['getsPerSecond'] for r in a if r['round']==i) for i in range(1,6)]
 report+=f'- {api}: {ratio:.3f}×; парные отношения {min(pairs):.3f}–{max(pairs):.3f}×.\n'
report+='\n## Задержка API-запроса\n\nGet и one-nio: выборка 1/16, один ключ. MultiGet: каждый запрос до 32 ключей целиком, включая consume; делить перцентили на 32 нельзя.\n\n| API | Память, ГиБ | p50 / p95 / p99 / p99.9, мкс (медианы) |\n|---|---:|---:|\n'
for (api,mem),g in groups.items():
 vals=[st.median(r['requestMetrics'][k] for r in g) for k in ('p50Us','p95Us','p99Us','p999Us')]
 report+=f"| {api} | {mem} | "+' / '.join(f'{v:.3f}' for v in vals)+' |\n'
report+='\n## Ресурсы\n\nМедианы по пяти запускам; RSS и file cache — снимки в конце измерения.\n\n| API | ГиБ | CPU time, с | RSS, МиБ | File cache, МиБ | Чтение, МиБ | Major faults | GC, мс |\n|---|---:|---:|---:|---:|---:|---:|---:|\n'
for (api,mem),g in groups.items():
 vals=[st.median(r[k] for r in g) for k in ('cpuSeconds','rssEndMiB','fileCacheEndMiB','readMiB')]
 report+=f"| {api} | {mem} | "+' | '.join(f'{v:.2f}' for v in vals)+f" | {st.median(r['intervalFaults']['pgmajfault'] for r in g):.0f} | {st.median(r['gcMillis'] for r in g):.0f} |\n"
report+='\n## Каждый прогон\n\n| Раунд | API | ГиБ | GET/с | Время, с | CPU, % | p99 пакета, мс |\n|---|---|---:|---:|---:|---:|---:|\n'
for p in plan:
 r=indexed[p['label']]
 report+=f"| {p['round']} | {p['api']} | {p['memoryGiB']} | {r['getsPerSecond']:.0f} | {r['seconds']:.3f} | {r['cpuPctOneCore']:.2f} | {r['batchP99Ms']:.3f} |\n"
report+='\n## Фоновые обновления\n\nПоказываются медианы пяти запусков. Если достигнуто менее 95 RPS, это явно отмечается как недостигнутая нагрузка.\n\n| API | ГиБ | Updates/s | p50 / p95 / p99 / p99.9, мкс |\n|---|---:|---:|---:|\n'
for (api,mem),g in groups.items():
 vals=[st.median(r['mutationMetrics'][k] for r in g) for k in ('actualRps','p50Us','p95Us','p99Us','p999Us')]
 report+=f"| {api} | {mem} | {vals[0]:.2f} | "+' / '.join(f'{v:.3f}' for v in vals[1:])+' |\n'
for r in rows:
 if r['mutationMetrics']['actualRps']<95: report+=f"\nНагрузка ниже цели: {r['label']}, {r['mutationMetrics']['actualRps']:.2f} updates/s.\n"
report+='\n## Воспроизведение\n\n```powershell\n./run-wal4.ps1 -Resume\npython analyze.py --suite wal4\npython report-wal4.py\n```\n\nСтенд и ограничения интерпретации прежние: WSL2/NVMe, гостевой Direct I/O не исключает кеш хоста/накопителя; seccomp=unconfined только для стенда. Обычный RocksDB Get не использует io_uring.\n'
baseline=json.loads((root/'results/mutation4/summary.json').read_text())
report+='\n## Сравнение с предыдущей серией без WAL\n\nЭто разные серии во времени, а не парный эксперимент; проценты ниже описательные.\n\n| API | ГиБ | WAL GET/с | Без WAL GET/с | Разница, % |\n|---|---:|---:|---:|---:|\n'
for (api,mem),g in groups.items():
 a=st.median(r['getsPerSecond'] for r in g)
 b=st.median(r['getsPerSecond'] for r in baseline if r['api']==api and r['memoryGiB']==mem)
 report+=f'| {api} | {mem} | {a:.0f} | {b:.0f} | {100*(a/b-1):+.2f} |\n'
report+=interpretation
(root/'WAL4.md').write_text(report)
(folder/'summary.json').write_text(json.dumps(rows,indent=2)+'\n')
print(report)
