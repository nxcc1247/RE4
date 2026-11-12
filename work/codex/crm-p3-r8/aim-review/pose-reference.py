"""Geometric reference for a chest-pivot first beam. No bullet/laser replacement."""
import math

def sub(a,b):return [x-y for x,y in zip(a,b)]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def scale(a,s):return [x*s for x in a]
def add(a,b):return [x+y for x,y in zip(a,b)]
def unit(a):return scale(a,1/math.sqrt(dot(a,a)))
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def target_from_ray(origin,direction,center,target):
    d=unit(direction);o=sub(origin,center);t=sub(target,center)
    proj=dot(o,d);depth=dot(t,t)-dot(o,o)+proj*proj
    if depth<=0:return None
    length=-proj+math.sqrt(depth)
    if length<500:return None
    a=unit(add(o,scale(d,length)));b=unit(t)
    q=cross(a,b);w=1+dot(a,b)
    if w<1.5:return None
    return unit([*q,w])
def rot(q,v):
    c=cross(q[:3],v);return add(v,scale(add(scale(c,q[3]),cross(q[:3],c)),2))
def transform(matrix,p,point):
    return [dot(matrix[k*4:k*4+3],p)+(matrix[4*k+3]if point else 0) for k in range(3)]
def rotate_matrix(m,center,q):
    cols=[rot(q,[m[i],m[4+i],m[8+i]]) for i in range(3)]
    cols.append(add(center,rot(q,sub([m[3],m[7],m[11]],center))))
    return [cols[c][r] for r in range(3) for c in range(4)]
