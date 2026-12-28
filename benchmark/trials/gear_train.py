import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools, cadquery as cq
from cadtools.lib_gears import gear_pair
H=os.environ.get("TRIAL_OUT", ".")
p=gear_pair(2,18,45,15,10,14); q=gear_pair(2,20,40,15,14,14,at=(p["a"],0,20))
A=cq.Assembly(name="gt")
A.add(p["gear1"],name="PINION"); A.add(p["gear2"],name="WHEEL"); A.add(q["gear1"],name="PINION_2"); A.add(q["gear2"],name="WHEEL_2")
cyl=lambda x,d,z0,z1: cq.Workplane(origin=(x,0,z0)).circle(d/2).extrude(z1-z0)
A.add(cyl(0,10,-20,50),name="S1"); A.add(cyl(p["a"],14,-20,50),name="S2"); A.add(cyl(p["a"]+q["a"],14,-20,50),name="S3")
A.add(cq.Workplane(origin=(60,0,-14)).rect(220,60).extrude(8).cut(cyl(0,10,-20,30)).cut(cyl(p["a"],14,-20,50)).cut(cyl(p["a"]+q["a"],14,-20,50)),name="PLATE")
A.add(cq.Workplane(origin=(60,0,40)).rect(220,60).extrude(8).cut(cyl(0,10,-20,60)).cut(cyl(p["a"],14,-20,60)).cut(cyl(p["a"]+q["a"],14,-20,60)),name="PLATE_T")
json.dump({"parts":{"PINION":{"material":"C45","motion":{"type":"rotate","with":["S1"]}},"WHEEL":{"material":"C45","motion":{"type":"rotate","with":["S2","PINION_2"]}},"PINION_2":{"material":"C45"},"WHEEL_2":{"material":"C45","motion":{"type":"rotate","with":["S3"]}},"PLATE":{"material":"S235"},"PLATE_T":{"material":"S235"},"S1":{"material":"C45"},"S2":{"material":"C45"},"S3":{"material":"C45"}}},open(H+"/gear_train.parts.json","w"))
json.dump({"gravity":False,"hold":["PLATE zmin","PLATE_T zmax","WHEEL_2 zmax"],"joined":["PINION + S1 press","WHEEL + S2 press","PINION_2 + S2 press","WHEEL_2 + S3 press"],"loads":[{"name":"motor","on":"S1","at":"zmax","Nm":[0,0,5],"locked":["WHEEL_2"],"often":"thousands"}]},open(H+"/gear_train.loads.json","w"))
if __name__=="__main__": A.export(H+"/gear_train.cad4ai")
