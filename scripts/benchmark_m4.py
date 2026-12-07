"""Windows M4: >=30 measured samples for CPU/RAM, DNS and policy delivery.

Run elevated with --pid (OGK service process) and --server/--device-id.
Only fixed neutral .example DNS queries are generated. Writes repeat the current
policy; audit rows are intentional measurements, not a change in child's quota.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from getpass import getpass
from http.cookiejar import CookieJar
import json
import math
from pathlib import Path
import statistics
import ssl
import sys
import time
from threading import Event
from urllib.request import HTTPCookieProcessor, HTTPSHandler, Request, build_opener

import dns.message
import dns.query
import psutil


def quantile(values, fraction):
    values=sorted(values)
    return values[math.ceil((len(values) - 1) * fraction)]


def sample_process(process, count):
    return [{'cpu_percent':process.cpu_percent(interval=.1),
             'rss_mb':process.memory_info().rss/(1024*1024)} for _ in range(count)]


def dns_samples(resolver, count, task=None):
    result=[]
    for index in range(count):
        query=dns.message.make_query(f'education-{index%40+1:03d}.example','A')
        start=time.perf_counter()
        try:
            dns.query.udp(query,resolver,timeout=3)
            result.append((time.perf_counter()-start)*1000)
        except Exception as error:
            raise RuntimeError(f'DNS {resolver}: sample {index+1} failed: {error}') from error
        if task:task()
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid',type=int,required=True)
    parser.add_argument('--server',required=True,help='HTTPS URL of OGK server')
    parser.add_argument('--device-id',required=True)
    parser.add_argument('--username',default='parent')
    parser.add_argument('--agent-url',default='http://127.0.0.1:8765')
    parser.add_argument('--ca',required=True,help='Lab CA PEM')
    parser.add_argument('--baseline-dns',default='1.1.1.1')
    parser.add_argument('--agent-dns',default='127.0.0.1')
    parser.add_argument('--samples',type=int,default=30)
    parser.add_argument('--output',type=Path,default=Path('benchmark_m4'))
    args=parser.parse_args()
    if sys.platform != 'win32' or args.samples<30:
        parser.error('Windows and at least 30 samples are required')
    process=psutil.Process(args.pid)
    context=ssl.create_default_context(cafile=args.ca)
    opener=build_opener(HTTPCookieProcessor(CookieJar()),HTTPSHandler(context=context))
    def api(route, payload=None, csrf=''):
        data=json.dumps(payload).encode() if payload is not None else None
        req=Request(args.server+route,data,{'Content-Type':'application/json','X-CSRF-Token':csrf},
                    method='POST' if route.endswith('/login') else 'PUT' if data is not None else 'GET')
        with opener.open(req,timeout=8) as response:
            return json.load(response)
    csrf=api('/api/session')['csrf']
    session=api('/api/login',{'username':args.username,'password':getpass('Mật khẩu phụ huynh: ')},csrf)
    csrf=session['csrf']
    def local_state():
        with __import__('urllib.request',fromlist=['urlopen']).urlopen(args.agent_url+'/api/state',timeout=3) as r:
            return json.load(r)
    current=next(d for d in api('/api/parent/overview')['devices'] if d['id']==args.device_id)
    def quota_minutes(key):
        seconds = current.get(key)
        return (current['daily_seconds'] if seconds is None else seconds) // 60
    payload={'weekday_minutes':quota_minutes('weekday_seconds'),
             'weekend_minutes':quota_minutes('weekend_seconds')}
    idle=sample_process(process,args.samples)
    baseline=dns_samples(args.baseline_dns,args.samples)
    active=dns_samples(args.agent_dns,args.samples)
    finished = Event()
    def apply_dns_load():
        while not finished.is_set():
            dns_samples(args.agent_dns, 1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        workers = [pool.submit(apply_dns_load) for _ in range(2)]
        try:
            peak=sample_process(process,args.samples)
        finally:
            finished.set()
        for worker in workers:
            worker.result()
    policy=[]
    for _ in range(args.samples):
        before=local_state()['policy_version']
        start=time.perf_counter()
        api(f'/api/parent/devices/{args.device_id}/policy',payload,csrf)
        for _poll in range(650):
            if local_state()['policy_version']>before:
                policy.append((time.perf_counter()-start)*1000)
                break
            time.sleep(.1)
        else:
            raise RuntimeError('Policy was not observed on agent within 65s')
    rows=[]
    samples=[]
    for metric,values,unit in (
        ('CPU rảnh',[r['cpu_percent'] for r in idle],'%'),('RAM rảnh',[r['rss_mb'] for r in idle],'MiB'),
        ('CPU cao điểm',[r['cpu_percent'] for r in peak],'%'),('RAM cao điểm',[r['rss_mb'] for r in peak],'MiB'),
        ('DNS gốc',baseline,'ms'),('DNS qua agent',active,'ms'),('Policy → agent',policy,'ms')):
        samples.extend((metric,i,value,unit) for i,value in enumerate(values,1))
        rows.append({'metric':metric,'samples':len(values),'mean':round(statistics.mean(values),2),
                     'p50':round(quantile(values,.5),2),'p95':round(quantile(values,.95),2),'unit':unit})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.with_name(args.output.stem+'_samples.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f)
        writer.writerow(('metric','sample','value','unit'))
        writer.writerows(samples)
    with args.output.with_suffix('.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)
    markdown=['| Chỉ số | Mẫu | Trung bình | p50 | p95 | Đơn vị |','|---|---:|---:|---:|---:|---|']
    markdown.extend(f"| {r['metric']} | {r['samples']} | {r['mean']} | {r['p50']} | {r['p95']} | {r['unit']} |" for r in rows)
    args.output.with_suffix('.md').write_text('\n'.join(markdown)+'\n',encoding='utf-8')
    print('\n'.join(markdown))


if __name__=='__main__':
    main()
