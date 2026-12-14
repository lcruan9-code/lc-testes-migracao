import sys; sys.path.insert(0,'.')
from dumpparse import load_dump
ref=load_dump(sys.argv[1])[1]['produto']; new=load_dump(sys.argv[2])[1]['produto']
r=lambda P,k: sum(p[k] is None for p in P)/len(P)
print([(k, round(r(new,k),2), round(r(ref,k),2)) for k in new[0] if r(new,k)>0.5 and r(ref,k)<0.05])
