"""Offline timing audit; reads installed tables and outputs derived metrics only."""
import struct,sys,math,csv,bisect
from pathlib import Path
from functools import lru_cache
from itertools import groupby
import prepare_vilgax_import as m
from merge_alien_streams import entries,channel_records,animation_time_range

g=Path(sys.argv[1])/'game/global'
p=entries((g/'g_cb.xbx').read_bytes());clips=m.table(p[13]);ch=channel_records(p[9]);sk=m.table(p[12])[0x8b21e1f6]
assert struct.unpack_from('>I',sk,52+44*44)[0]==193
slots={0x549d5666:'Circulo',0x239a66f0:'Triangulo',0xba93374a:'Quadrado',0xcaf9c3c5:'X'}
def norm(q):return tuple(x/math.hypot(*q) for x in q)
@lru_cache(None)
def keys(i):
 b=ch[i];assert b[0] in (1,12,16)
 if b[0]==16:return [(t*160,norm((-x/32767,-y/32767,-z/32767,w/127))) for x,y,z,w,t in struct.iter_unpack('>3hbB',b[8:])]
 return [(t,(x,y,z)) for t,x,y,z in struct.iter_unpack('>4f',b[8:])]
def sample(i,t):
 v=keys(i);j=bisect.bisect_right(v,t,key=lambda a:a[0]);
 if j in (0,len(v)):return v[max(0,j-1)][1]
 a,x=v[j-1];b,y=v[j];f=(t-a)/(b-a)
 if len(x)==4 and sum(s*r for s,r in zip(x,y))<0:y=[-z for z in y]
 q=tuple(s+(r-s)*f for s,r in zip(x,y));return norm(q) if len(x)==4 else q

def cross(a,b):return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))
def audit(k):
 c=clips[k];ids=m.bone_ids(c);start,end=animation_time_range(c,ch);frames=round((end-start)/160);assert frames*160==end-start
 def idx(tag):return struct.unpack_from('>3I',c,216+12*ids.index(tag))
 root=idx(0);ball=idx(193);body=idx(31);points=[];states=[];rot=[]
 for j in range(frames+1):
  t=start+160*j;pos,q,scale=[sample(i,t) for i in root];v,spin,size=[sample(i,t) for i in ball];v=[x*y for x,y in zip(v,scale)];a=cross(q,v);b=cross(q,a)
  points.append(tuple(pos[i]+v[i]+2*(q[3]*a[i]+b[i]) for i in range(3)))
  states.append(('B' if max(size)>.5 else '')+('C' if max(sample(body[2],t))>.5 else '') or '-')
  rot.append(spin)
 turns=sum(math.acos(min(1,abs(sum(x*y for x,y in zip(u,v)))))/math.pi for u,v in zip(rot,rot[1:]))
 contacts=[j for j in range(1,frames) if 'B' in states[j] and points[j][1]<.8 and points[j-1][1]>points[j][1]<=points[j+1][1]]
 phases=' '.join('%s:%d-%d'%(s,ii[0][0],ii[-1][0]) for s,v in groupby(enumerate(states),lambda a:a[1]) if (ii:=list(v)))
 return [c[:64].split(bytes(1))[0].decode(),frames,round(frames/30,4),phases,round(turns,3),' '.join(map(str,contacts)),' '.join(str(round(j/30,3)) for j in contacts)]
rows=[]
for n in ('cb','ucb'):
 data=(g/f'scripts/atk_{n}.ddf').read_bytes();records=list(struct.iter_unpack('>56I',data[4:]))
 for slot,name in slots.items():
  rr=[w for w in records if w[40]==slot];assert len(rr)==3 and len({(w[7:10],w[13],w[16],w[25]) for w in rr})==1
  w=rr[0];travel=struct.unpack('>f',struct.pack('>I',w[13]))[0]
  for phase,k in zip(('entrada','principal','saida'),w[7:10]):
   if k:rows.append([n,name,phase,round(travel,3) if phase=='principal' else '',*audit(k)])
for name in ('run_in_01','run_01','run_out_01'):
 k,=[k for k,c in clips.items() if c.startswith(name.encode()+b'\0')];rows.append(['cb','corrida','ciclo','',*audit(k)])
for row in rows:print(*row)
if len(sys.argv)>2:
 with Path(sys.argv[2]).open('x',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f,delimiter=';');w.writerow(['Forma','Controle','Fase','Avanco configurado','Clipe','Intervalos 30 Hz','Segundos nominais','B bola C corpo (indices locais)','Rotacao local acumulada (voltas)','Minimos de altura candidatos','Tempos locais (s)']);w.writerows(rows)
