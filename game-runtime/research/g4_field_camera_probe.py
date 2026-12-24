"""Compare camera ray coverage on exported G4 ground triangles, without adding art.
This is an approximation of ordinary camera positions, not a native controller trace.
"""
import json, math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/scenes/dorm_exterior"
scene = json.loads((SOURCE / "scene.json").read_text(encoding="utf-8"))
geometry = (SOURCE / "geometry.bin").read_bytes()
ground = []
for draw in scene["draws"]:
    if draw["field_curve"] != 1:
        continue
    vertices = np.frombuffer(geometry, dtype="<f4", count=draw["vertex_count"]*9,
                             offset=draw["vertex_offset"]).reshape(-1,9)[:,:3]
    indices = np.frombuffer(geometry, dtype="<u4", count=draw["index_count"],
                            offset=draw["index_offset"]).reshape(-1,3)
    ground.extend(vertices[indices])
ground = np.array(ground, dtype=float)
radius = 83148/4096
focal = 1/math.tan(math.radians(18))
right = np.array([1,0,0])

def misses(y,z,z_offset,pitch):
    eye = np.array([76.52,y+35645/4096,z+z_offset])
    center = eye[2]+10444/4096
    angle=(center-ground[:,:,2])*math.pi/64
    triangles=ground.copy()
    triangles[:,:,1]=(radius+ground[:,:,1])*np.cos(angle)-radius
    triangles[:,:,2]=center-(radius+ground[:,:,1])*np.sin(angle)
    e1=triangles[:,1]-triangles[:,0]
    e2=triangles[:,2]-triangles[:,0]
    relative=eye-triangles[:,0]
    q=np.cross(relative,e1)
    forward=np.array([0,math.sin(math.radians(pitch)),-math.cos(math.radians(pitch))])
    up=np.cross(right,forward)
    result=0
    for x in np.linspace(0,1280,9):
        for screen_y in (0,45,90,135):
            ray=forward+right*((2*x/1280-1)*(1280/720)/focal)+up*((1-2*screen_y/720)/focal)
            h=np.cross(ray,e2)
            det=np.einsum("ij,ij->i",e1,h)
            inv=np.divide(1,det,out=np.zeros_like(det),where=np.abs(det)>1e-7)
            u=inv*np.einsum("ij,ij->i",relative,h)
            v=inv*np.einsum("j,ij->i",ray,q)
            depth=inv*np.einsum("ij,ij->i",e2,q)
            result += not ((det>1e-7)&(u>=0)&(v>=0)&(u+v<=1)&(depth>1)).any()
    return result

for y,z in ((3,49),(3,54),(1.5,57),(0,65)):
    old=misses(y,z,(36151-22049)/4096,-261152/4096)
    new=misses(y,z,2-.5*min(1,max(0,y/3)),-70)
    print(f"terrain y={y} z={z}: prior {old}/36 miss, new {new}/36 miss",flush=True)
