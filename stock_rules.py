import math,re
from collections import defaultdict

def valid(d):
    def txt(v): return isinstance(v,str) and len(v)<=5000
    def num(v): return type(v) in (int,float) and math.isfinite(v) and 0<=v<=1e12
    def integer(v): return num(v) and v==int(v)
    if not isinstance(d,dict) or d.get('version')!=1 or not all(isinstance(d.get(k),list) for k in ('purchases','usage','masters')): raise ValueError('Invalid backup format')
    ids=set()
    for kind,fields,nums,ints in [('purchases','id lot supplier shape size quality','ct rate payment','pcs'),('usage','id lot tag type shape size karigar remarks','issuedCt returnCt','issuedPcs returnPcs')]:
        for r in d[kind]:
            if not isinstance(r,dict) or not all(txt(r.get(k)) for k in fields.split()) or not all(num(r.get(k)) for k in nums.split()) or not all(integer(r.get(k)) for k in ints.split()) or not isinstance(r.get('date'),str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',r['date']): raise ValueError('Invalid entry fields')
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',r['id']) or r['id'] in ids or not all(r[k].strip() for k in ('lot','shape','size')): raise ValueError('Missing or duplicate record ID / fields')
            ids.add(r['id'])
            if kind=='usage' and (r['returnCt']>r['issuedCt'] or r['returnPcs']>r['issuedPcs'] or not (r.get('sale') is None or num(r['sale']))): raise ValueError('Invalid usage quantities or sale amount')
    for r in d['masters']:
        if not isinstance(r,dict) or not all(txt(r.get(k)) for k in ('shape','size')): raise ValueError('Invalid master list')

def balances(d):
    result=defaultdict(lambda:[0.,0.])
    for r in d['purchases']:
        b=result[(r['shape'].strip().lower(),r['size'].strip().lower())];b[0]+=r['ct'];b[1]+=r['pcs']
    for r in d['usage']:
        b=result[(r['shape'].strip().lower(),r['size'].strip().lower())];b[0]-=r['issuedCt']-r['returnCt'];b[1]-=r['issuedPcs']-r['returnPcs']
    return result

def changes(old,new,role):
    desc=[]
    for k in ('purchases','usage'):
        a={r['id']:r for r in old[k]}; b={r['id']:r for r in new[k]}
        removed=a.keys()-b.keys(); added=b.keys()-a.keys(); modified=[i for i in a.keys()&b.keys() if a[i]!=b[i]]
        if role!='admin' and removed: raise PermissionError('Only admin may delete records')
        for verb,ids,records in [('Added',added,b),('Edited',modified,b),('Deleted',removed,a)]:
            for i in sorted(ids):
                r=records[i];desc.append(f"{verb} {k}: Lot {r['lot']}, {r['shape']} {r['size']} ({i})")
    if old['masters']!=new['masters']:
        if role!='admin': raise PermissionError('Only admin may change master data')
        desc.append('Updated master sizes')
    before=balances(old); after=balances(new)
    for k,v in after.items():
        if v[0]<min(0,before[k][0])-1e-7 or v[1]<min(0,before[k][1]): raise ValueError('This change would create or increase negative stock')
    if len(desc)>20: return '; '.join(desc[:20])+f'; +{len(desc)-20} further changes'
    return '; '.join(desc) or 'Saved without record changes'

