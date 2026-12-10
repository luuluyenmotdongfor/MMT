"""One owner-scoped report source for parent, child-view and weekly exports."""
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from io import StringIO
import csv
import unicodedata

from shared.crypto import decrypt
from shared.common import VIETNAM, today


def summary(c, owner_id, child_id, measurement_mode=None):
    end_day = date.fromisoformat(today())
    start_day = end_day - timedelta(days=6)
    start = start_day.isoformat()
    scope = (owner_id, measurement_mode, child_id, child_id)
    params = (*scope, start)
    rows = c.execute("""SELECT u.day,SUM(u.seconds) AS seconds FROM usage u
        JOIN devices d ON d.id=u.device_id WHERE d.owner_id=? AND d.measurement_mode=COALESCE(?,d.measurement_mode)
        AND (? IS NULL OR d.child_id=?) AND u.day>=? GROUP BY u.day""", (*scope, (end_day-timedelta(days=27)).isoformat())).fetchall()
    totals = {r['day']: r['seconds'] for r in rows}
    week = [{'day':(date.fromisoformat(start)+timedelta(days=i)).isoformat(),
             'seconds':totals.get((date.fromisoformat(start)+timedelta(days=i)).isoformat(),0)} for i in range(7)]
    weeks = []
    for offset in (21, 14, 7, 0):
        first = start_day - timedelta(days=offset)
        last = first + timedelta(days=6)
        seconds = sum(value for day, value in totals.items() if first.isoformat() <= day <= last.isoformat())
        weeks.append({'start':first.isoformat(), 'end':last.isoformat(), 'seconds':seconds})
    apps = c.execute("""SELECT a.name,SUM(u.seconds) AS seconds FROM application_usage u
        JOIN applications a ON a.device_id=u.device_id AND a.app_id=u.app_id
        JOIN devices d ON d.id=u.device_id WHERE d.owner_id=? AND d.measurement_mode=COALESCE(?,d.measurement_mode)
        AND (? IS NULL OR d.child_id=?) AND u.day>=?
        GROUP BY a.name ORDER BY seconds DESC LIMIT 10""", params).fetchall()
    domains = Counter()
    blocked = 0
    midnight = datetime.combine(date.fromisoformat(start), time.min, VIETNAM)
    utc_start = midnight.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    for r in c.execute("""SELECT e.type,e.subject,e.device_id,e.idempotency_key FROM events e
        JOIN devices d ON d.id=e.device_id WHERE d.owner_id=? AND d.measurement_mode=COALESCE(?,d.measurement_mode)
        AND (? IS NULL OR e.child_id=?) AND e.ts>=? AND e.type IN
        ('domain_query','blocked_domain','blocked_app')""", (*scope, utc_start)):
        if r['type'].startswith('blocked_'):
            blocked += 1
        if r['type'] == 'domain_query' and r['subject']:
            domains[decrypt(r['subject'],f"event:{r['device_id']}:{r['idempotency_key']}")] += 1
    return {'day':end_day.isoformat(),'weeks':weeks,'week':week,'today_seconds':week[-1]['seconds'],
            'week_seconds':sum(r['seconds'] for r in week),
            'top_apps':[{'subject':r['name'],'seconds':r['seconds']} for r in apps],
            'top_domains':[{'subject':domain,'queries':n} for domain,n in domains.most_common(10)],
            'blocked_count':blocked}


def csv_bytes(data):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(['Ngay','Thoi gian (giay)'])
    writer.writerows((r['day'],r['seconds']) for r in data['week'])
    writer.writerow(['Ung dung','Thoi gian (giay)'])
    writer.writerows(("'"+a['subject'] if a['subject'][:1] in '=+-@' else a['subject'],a['seconds']) for a in data['top_apps'])
    writer.writerow(['Ten mien','So truy van'])
    writer.writerows((r['subject'],r['queries']) for r in data['top_domains'])
    writer.writerow(['So lan chan',data['blocked_count']])
    return ('\ufeff'+output.getvalue()).encode('utf-8')


def pdf_bytes(data):
    """Small dependency-free PDF, text rendered in readable unaccented Vietnamese."""
    lines=['BAO CAO SU DUNG MAY - 7 NGAY',f"Tong: {data['week_seconds']} giay; chan: {data['blocked_count']} lan",'Theo ngay:']
    lines += [f"{r['day']}: {r['seconds']} giay" for r in data['week']]
    lines += ['Top ung dung:']+[f"{a['subject']}: {a['seconds']} giay" for a in data['top_apps']]
    lines += ['Top ten mien:']+[f"{r['subject']}: {r['queries']} truy van" for r in data['top_domains']]
    def pdf_text(value):
        plain=''.join(ch for ch in unicodedata.normalize('NFKD',value) if not unicodedata.combining(ch))
        return plain.encode('ascii','replace').decode().replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
    commands=['BT /F1 11 Tf 40 800 Td 15 TL']
    for line in lines[:48]:
        commands.append(f'({pdf_text(line[:100])}) Tj T*')
    commands.append('ET')
    stream='\n'.join(commands).encode('ascii')
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
             b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
             b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
    pdf=b'%PDF-1.4\n'; offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(pdf));pdf+=f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n'
    xref=len(pdf);pdf+=f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode()
    pdf+=b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets[1:])
    return pdf+f'trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode()
