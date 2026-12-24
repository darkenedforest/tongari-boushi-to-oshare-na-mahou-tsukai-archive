"""Bake original G4 school_door skeletal curves for the authored attached leaves."""
from pathlib import Path
import argparse, hashlib, json, math, sys
import numpy as np

def main():
    p=argparse.ArgumentParser()
    p.add_argument("online",type=Path)
    online=p.parse_args().online.resolve()
    root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(online/"Engineering/Research"),str(online/"Engineering/Convert")]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_animation_curves import CharacterAnimationCgfx
    sha=lambda b:hashlib.sha256(b).hexdigest()
    archive=G4/"model/map/object/season/map_field_object_anime.tarc"
    raw,entries=tbaf_members(archive)
    stored=member(raw,entries["anime.bcres"])
    data=decompress_lz11(stored) if stored[0]==17 else stored
    parser=CharacterAnimationCgfx(data)
    anim=parser.animation(next(x for x in parser.dictionary(parser.ptr(32+9*8)) if x["name"]=="school_door"))
    assert anim["frame_endpoint"]==50
    mpath=online/"Checks/G4_Exterior_school_door.json"
    model_data=json.loads(mpath.read_text(encoding="utf-8-sig"))["models"][0]
    scene=json.loads((root/"assets/scenes/dorm_exterior/scene.json").read_text(encoding="utf8"))
    object_,=[x for x in scene["object_instances"] if x["model"]=="school_door"]
    assert object_["yaw"]==0
    origin=object_["origin"]
    mat=lambda v:np.array([[v[f"M{i}{j}"] for j in range(1,5)] for i in range(1,5)],float)
    tr=np.eye(4);tr[3,:3]=origin
    parent=mat(model_data["bones"][0]["local"])
    model=mat(model_data["transform"]["local"])
    result={}
    for leaf,expected in (("door_l",12),("door_r",11)):
        bone=next(x for x in model_data["bones"] if x["Name"]==leaf)
        mesh=next(x for x in model_data["meshes"] if x["MeshNodeName"]==leaf)
        assert bone["ParentIndex"]==0 and all(s["skinning"]["symbol"]=="None" and s["bone_indices"]==[bone["Index"]] for s in mesh["submeshes"])
        assert bone["rotation"]["X"]==bone["rotation"]["Z"]==0
        track=next(t for t in anim["tracks"] if t["name"]==leaf)
        ry=next(c for c in track["components"] if c["channel"]=="ry")
        assert ry["quantization"]=="UnifiedHermite32" and not ry["is_linear_bit"]
        keys=ry["keys"]
        assert len(keys)==expected
        def curve(f):
            if f<=keys[0]["frame"]:return keys[0]["value"]
            if f>=keys[-1]["frame"]:return keys[-1]["value"]
            a,b=next((a,b) for a,b in zip(keys,keys[1:]) if a["frame"]<=f<=b["frame"])
            dt=b["frame"]-a["frame"];t=(f-a["frame"])/dt
            return ((2*t**3-3*t*t+1)*a["value"]+(t**3-2*t*t+t)*dt*a["source_out_slope"]
                    +(-2*t**3+3*t*t)*b["value"]+(t**3-t*t)*dt*b["source_in_slope"])
        def pose(yaw):
            c,s=math.cos(yaw),math.sin(yaw)
            turn=np.array([[c,0,-s,0],[0,1,0,0],[s,0,c,0],[0,0,0,1]])
            out=np.diag([bone["scale"][k] for k in "XYZ"]+[1.])@turn
            out[3,:3]=[bone["translation"][k] for k in "XYZ"]
            return out
        native=mat(bone["local"])
        assert np.max(np.abs(pose(0)-native))<1e-5
        bind=native@parent@model
        matrices=[]
        for i in range(101):
            current=pose(curve(i/2))@parent@model
            delta=np.linalg.inv(tr)@np.linalg.inv(bind)@current@tr
            matrices.append(delta.reshape(-1).tolist())
        for k in [0,-1]:
            assert np.max(np.abs(np.array(matrices[k]).reshape(4,4)-np.eye(4)))<1e-5
        assert abs(curve(20))>1.25
        result[leaf]={"bone":bone["Index"],"source_key_count":expected,"matrices":matrices}
    out={"source":archive.relative_to(online).as_posix(),"archive_sha256":sha(raw),"member_sha256":sha(data),
         "animation":"school_door","source_frame_endpoint":50,"frames_per_sample":.5,"model_inspection_sha256":sha(mpath.read_bytes()),
         "origin":origin,"leaves":result,"scope":"Original skeletal curves, both attached leaves; normal preview route timing adapts those frames."}
    (root/"assets/scenes/dorm_exterior/school_door_motion.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    print("Original school motion: 101 samples for each door leaf, 12/11 native keys; endpoints match bind")
if __name__=="__main__":main()
