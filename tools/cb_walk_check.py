"""Read local leg positions from a resident bank. No renderer needed."""
from merge_alien_streams import entries,channel_records
from math import sqrt
import struct,sys
from pathlib import Path
WALK=0x58ea0dcd
IDLE=0xdf190cde

def mul(a,b):
 w,x,y,z=a;v,i,j,k=b
 return (w*v-x*i-y*j-z*k,w*i+x*v+y*k-z*j,w*j+y*v+z*i-x*k,w*k+z*v+x*j-y*i)
def inv(q):return (q[0],-q[1],-q[2],-q[3])
def rot(q,p):return mul(mul(q,(0,*p)),inv(q))[1:]
def norm(q):
 n=sqrt(sum(i*i for i in q));return tuple(i/n for i in q)
def sample(c,f):
 if c[0]==16:keys=[(t,norm((w/127,-x/32767,-y/32767,-z/32767))) for x,y,z,w,t in struct.iter_unpack('>3hbB',c[8:])]
 else:keys=[(t/160,(x,y,z)) for t,x,y,z in struct.iter_unpack('>4f',c[8:])]
 if f<=keys[0][0]:return keys[0][1]
 for (t,a),(u,b) in zip(keys,keys[1:]):
  if t<f<=u:
   r=(f-t)/(u-t);s=-1 if c[0]==16 and sum(x*y for x,y in zip(a,b))<0 else 1
   v=tuple(x*(1-r)+y*r*s for x,y in zip(a,b));return norm(v) if c[0]==16 else v
 return keys[-1][1]
class Pose:
 def __init__(self,blob,key=WALK):
  a=entries(blob);self.ch=channel_records(a[9]);self.clip=entries(a[13])[key];self.sk=entries(a[12])[0x8b21e1f6]
  self.ids=struct.unpack_from('>45H',self.clip,88);self.refs=list(struct.iter_unpack('>3I',self.clip[216:]))
 def world(self,f):
  out={}
  for i in (0,1,2,36,37,38,39,40,41,42,43):
   assert self.ids[i]==struct.unpack_from('>I',self.sk,52+44*i)[0]&0xffffff
   p,q,s=(sample(self.ch[j],f) for j in self.refs[i]);par=self.sk[52+44*i]
   if par!=255:
    pp,pq,ps=out[par];p=tuple(a+b for a,b in zip(pp,rot(pq,tuple(x*y for x,y in zip(ps,p)))));q=mul(pq,q);s=tuple(x*y for x,y in zip(ps,s))
   out[i]=(p,q,s)
  return out
if __name__=='__main__':
 data=Path(sys.argv[1]).read_bytes()
 for key in (WALK,IDLE):
  p=Pose(data,key);print(hex(key));
  for f in range(0,46,5):
   m=p.world(f);print(f,*[tuple(round(x,3) for x in m[i][0]) for i in (38,42,39,43)])
