"""Typed local search configuration editor. Save a NEW config; never overwrite."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
from copy import deepcopy
from .events import write_json
from .target_search import read_config,number
from .astronomy import _utc
from .ephemeris import BODIES

def blank_config():
    return dict(format_version=1,site=dict(latitude_deg=None,longitude_deg=None,height_m=None),
        catalog=None,manifest=None,labels=None,gaia=False,allow_prediction=False,gate_px=5,targets=[],photos=[])

def relative_file(base,path):
    p=Path(path).resolve(strict=True)
    if not p.is_file() or not p.is_relative_to(base):raise ValueError("input must be a file below the configuration folder")
    return p.relative_to(base).as_posix()

def check_configuration(obj,base):
    """Basic input checks before saving; full scientific gates belong to search."""
    for k,lo,hi in (("latitude_deg",-90,90),("longitude_deg",-180,180),("height_m",-12000,100000)):
        number(obj["site"][k],lo,hi)
    number(obj["gate_px"],.5,20)
    def checked(value):
        if not isinstance(value,str) or not value:raise ValueError("required local file is missing")
        p=Path(value)
        if p.is_absolute() or p.drive or ".." in p.parts:raise ValueError("relative file path required")
        return relative_file(base,base/p)
    for k in ("catalog","manifest"):checked(obj[k])
    if obj["labels"] is not None:checked(obj["labels"])
    if not 2<=len(obj["photos"])<=16 or not 1<=len(obj["targets"])<=16:raise ValueError("2–16 photos and 1–16 targets required")
    seen=set();last=None
    for item in obj["photos"]:
        key=checked(item["file"]);checked(item["model"]);t=_utc(item["utc_mid"])
        if key in seen or (last is not None and t<=last):raise ValueError("distinct photos in increasing UTC order required")
        seen.add(key);last=t
        exp=item["exposure_s"]
        if exp is not None:number(exp,.000001,30)
        lo,hi=item["black"],item["white"]
        if (lo is None)!=(hi is None) or (lo is not None and (number(lo,-1e30,1e30)>=number(hi,-1e30,1e30))):raise ValueError("supply both ordered stretch bounds or neither")
    for target in obj["targets"]:
        kind=target["kind"]
        if kind=="STAR":
            if not target["id"].strip():raise ValueError("star ID/name required")
        elif kind=="BODY":
            if target["id"] not in BODIES:raise ValueError("unsupported solar-system body")
        elif kind=="SATELLITE":
            if not target["name"].strip() or not target["source"].strip():raise ValueError("satellite name and TLE source required")
            from .satellite import load_tle
            load_tle(target["line1"],target["line2"])
        else:raise ValueError("unsupported target kind")
    return obj

class PhotoDialog(simpledialog.Dialog):
    def __init__(self,parent,item,base):
        self.item=item;self.base=base;self.result=None
        super().__init__(parent,title="Photo metadata")
    def body(self,frame):
        self.vars={}
        for i,(k,label) in enumerate((("file","Photo"),("model","Optical model JSON"),("utc_mid","Exposure midpoint UTC"),("exposure_s","Exposure seconds"),("black","Black stretch"),("white","White stretch"))):
            ttk.Label(frame,text=label).grid(row=i,column=0,sticky="w")
            v=self.item.get(k);var=tk.StringVar(value="" if v is None else str(v));self.vars[k]=var
            ttk.Entry(frame,textvariable=var,width=52).grid(row=i,column=1,padx=4,pady=3)
            if k in ("file","model"):
                ttk.Button(frame,text="Browse",command=lambda v=var:self.choose(v)).grid(row=i,column=2)
        ttk.Label(frame,text="UTC offset required (e.g. 2020-01-01T00:00:00Z); do not infer from filename.").grid(row=6,column=0,columnspan=3)
    def choose(self,var):
        p=filedialog.askopenfilename(parent=self)
        if not p:return
        try:var.set(relative_file(self.base,p))
        except (OSError,ValueError) as e:messagebox.showerror("Input",str(e),parent=self)
    def validate(self):
        try:
            r={k:v.get().strip() for k,v in self.vars.items()}
            for k in ("file","model"):
                if not r[k]:raise ValueError("photo/model required")
                r[k]=relative_file(self.base,self.base/r[k])
            r["utc_mid"]=_utc(r["utc_mid"]).isoformat()
            for k in ("exposure_s","black","white"):r[k]=float(r[k]) if r[k] else None
            if r["exposure_s"] is not None:number(r["exposure_s"],.000001,30)
            if (r["black"] is None)!=(r["white"] is None) or (r["black"] is not None and not number(r["black"],-1e30,1e30)<number(r["white"],-1e30,1e30)):raise ValueError("invalid stretch bounds")
            self.result=r;return True
        except (ValueError,OSError,TypeError) as e:messagebox.showerror("Photo metadata",str(e),parent=self);return False

class TargetDialog(simpledialog.Dialog):
    def __init__(self,parent,item=None):
        self.item=item or {};self.result=None
        super().__init__(parent,title="Search target")
    def body(self,frame):
        self.kind=tk.StringVar(value=self.item.get("kind","STAR"))
        ttk.Label(frame,text="Kind").grid(row=0,column=0,sticky="w")
        ttk.Combobox(frame,textvariable=self.kind,values=("STAR","BODY","SATELLITE"),state="readonly").grid(row=0,column=1,sticky="w")
        self.vars={}
        for i,(k,label) in enumerate((("id","Star ID/name or body"),("name","Satellite display name"),("line1","TLE line 1"),("line2","TLE line 2"),("source","TLE source")),1):
            ttk.Label(frame,text=label).grid(row=i,column=0,sticky="w")
            v=tk.StringVar(value=self.item.get(k,""));self.vars[k]=v
            ttk.Entry(frame,textvariable=v,width=76).grid(row=i,column=1,padx=4,pady=3)
        ttk.Label(frame,text="Bodies: "+", ".join(BODIES)).grid(row=6,column=0,columnspan=2)
    def validate(self):
        try:
            kind=self.kind.get();v={k:x.get() for k,x in self.vars.items()}
            if kind=="STAR":
                if not v["id"].strip():raise ValueError("star ID/name required")
                self.result=dict(kind=kind,id=v["id"].strip())
            elif kind=="BODY":
                if v["id"].strip().lower() not in BODIES:raise ValueError("unsupported body")
                self.result=dict(kind=kind,id=v["id"].strip().lower())
            elif kind=="SATELLITE":
                from .satellite import load_tle
                load_tle(v["line1"],v["line2"])
                if not v["name"].strip() or not v["source"].strip():raise ValueError("satellite name/source required")
                self.result=dict(kind=kind,**{k:v[k] for k in ("name","line1","line2","source")})
            else:raise ValueError("invalid target kind")
            return True
        except (ValueError,ImportError) as e:messagebox.showerror("Target",str(e),parent=self);return False

class ModelDialog(simpledialog.Dialog):
    """No orientation input: deliberately creates an orientation-free model."""
    def __init__(self,parent):
        self.result=None
        super().__init__(parent,title="Create known-intrinsics model")
    def body(self,frame):
        self.vars={}
        for i,(key,label,default) in enumerate((("focal_px","Focal length (px)",""),("cx","Principal X (px)",""),("cy","Principal Y (px)",""),("max_theta_deg","Maximum ray angle (deg)",""),("k1","Radial k1","0"),("k2","Radial k2","0"),("p1","Tangential p1","0"),("p2","Tangential p2","0"))):
            ttk.Label(frame,text=label).grid(row=i,column=0,sticky="w")
            self.vars[key]=tk.StringVar(value=default);ttk.Entry(frame,textvariable=self.vars[key],width=22).grid(row=i,column=1,pady=3)
        self.projection=tk.StringVar(value="pinhole")
        ttk.Label(frame,text="Projection").grid(row=8,column=0,sticky="w")
        ttk.Combobox(frame,textvariable=self.projection,values=("pinhole","equidistant"),state="readonly").grid(row=8,column=1)
        ttk.Label(frame,text="Use measured/known intrinsics. Zero distortion is an assumption, not a calibration.\nOrientation will be solved separately for each photo.",wraplength=420).grid(row=9,column=0,columnspan=2)
    def validate(self):
        from .target_model import make_model
        try:
            camera={k:float(v.get()) for k,v in self.vars.items()};camera["projection"]=self.projection.get()
            self.result=make_model(camera);return True
        except (ValueError,TypeError) as e:messagebox.showerror("Optical model",str(e),parent=self);return False

class TargetConfigWindow(tk.Toplevel):
    def __init__(self,parent,output,callback,initial=None):
        super().__init__(parent);self.title("SagaAstro — Build search configuration");self.geometry("940x760")
        self.output=Path(output).resolve();self.base=self.output.parent;self.callback=callback
        self.obj=deepcopy(initial if initial is not None else blank_config())
        self.vars={};self.gaia=tk.BooleanVar(value=self.obj["gaia"]);self.eop=tk.BooleanVar(value=self.obj["allow_prediction"])
        site=ttk.LabelFrame(self,text="Observation site and pixel gate");site.pack(fill="x",padx=10,pady=4)
        for i,(k,label) in enumerate((("latitude_deg","Latitude °"),("longitude_deg","Longitude °"),("height_m","Elevation m"),("gate_px","Gate px"))):
            ttk.Label(site,text=label).grid(row=0,column=2*i,padx=4)
            v=self.obj["gate_px"] if k=="gate_px" else self.obj["site"][k]
            self.vars[k]=tk.StringVar(value="" if v is None else str(v));ttk.Entry(site,textvariable=self.vars[k],width=12).grid(row=0,column=2*i+1,padx=4)
        catalogs=ttk.LabelFrame(self,text="Local catalog files (relative to configuration folder)");catalogs.pack(fill="x",padx=10,pady=4)
        for k,label in (("catalog","Star CSV"),("manifest","Manifest JSON"),("labels","Optional names JSON")):
            row=ttk.Frame(catalogs);row.pack(fill="x",padx=4,pady=2)
            self.vars[k]=tk.StringVar(value=self.obj[k] or "")
            ttk.Label(row,text=label,width=20).pack(side="left");ttk.Entry(row,textvariable=self.vars[k]).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Browse",command=lambda k=k:self.choose(k)).pack(side="left",padx=4)
        row=ttk.Frame(catalogs);row.pack()
        ttk.Checkbutton(row,text="Gaia DR3",variable=self.gaia).pack(side="left")
        ttk.Checkbutton(row,text="Allow bundled predicted Earth orientation",variable=self.eop).pack(side="left")
        photos=ttk.LabelFrame(self,text="Photos: explicit UTC midpoint, exposure and per-photo model");photos.pack(fill="both",expand=True,padx=10,pady=4)
        self.photos=ttk.Treeview(photos,columns=("file","utc","exposure","model"),show="headings",height=5,selectmode="browse")
        for k,label,w in (("file","Photo",210),("utc","Midpoint UTC",245),("exposure","Exposure s",95),("model","Model JSON",210)):
            self.photos.heading(k,text=label);self.photos.column(k,width=w)
        self.photos.pack(fill="both",expand=True,padx=4,pady=3)
        row=ttk.Frame(photos);row.pack()
        for label,fn in (("Add photos",self.add_photos),("Edit selected",self.edit_photo),("Apply common model",self.common_model),("Create model",self.create_model),("Remove",self.remove_photo),("Sort by UTC",self.sort_photos)):
            ttk.Button(row,text=label,command=fn).pack(side="left",padx=3,pady=3)
        targets=ttk.LabelFrame(self,text="Specified targets");targets.pack(fill="both",expand=True,padx=10,pady=4)
        self.targets=ttk.Treeview(targets,columns=("kind","name","source"),show="headings",height=4,selectmode="browse")
        for k,label,w in (("kind","Kind",110),("name","Target ID/name",250),("source","TLE source",360)):
            self.targets.heading(k,text=label);self.targets.column(k,width=w)
        self.targets.pack(fill="both",expand=True,padx=4,pady=3)
        row=ttk.Frame(targets);row.pack()
        for label,fn in (("Add target",self.add_target),("Edit selected",self.edit_target),("Remove",self.remove_target)):
            ttk.Button(row,text=label,command=fn).pack(side="left",padx=3,pady=3)
        ttk.Label(self,text="No EXIF time assumed. Models require known intrinsics; orientation:null enables automatic attitude search. Satellite exposure required.").pack(pady=3)
        ttk.Button(self,text="Save new configuration",command=self.save).pack(pady=5)
        self.refresh()
    def choose(self,k):
        p=filedialog.askopenfilename(parent=self)
        if not p:return
        try:self.vars[k].set(relative_file(self.base,p))
        except (OSError,ValueError) as e:messagebox.showerror("Input",str(e),parent=self)
    def refresh(self):
        self.photos.delete(*self.photos.get_children());self.targets.delete(*self.targets.get_children())
        for i,p in enumerate(self.obj["photos"]):
            self.photos.insert("","end",iid=str(i),values=(p["file"],p["utc_mid"] or "UNSET",p["exposure_s"] if p["exposure_s"] is not None else "UNSET",p["model"] or "UNSET"))
        for i,t in enumerate(self.obj["targets"]):self.targets.insert("","end",iid=str(i),values=(t["kind"],t.get("id",t.get("name","")),t.get("source","")))
    def add_photos(self):
        paths=filedialog.askopenfilenames(parent=self)
        try:
            if len(self.obj["photos"])+len(paths)>16:raise ValueError("maximum 16 photos")
            names=[relative_file(self.base,p) for p in paths]
            if len(set(names))!=len(names) or set(names)&{p["file"] for p in self.obj["photos"]}:raise ValueError("duplicate photo")
            self.obj["photos"].extend(dict(file=p,model=None,utc_mid=None,exposure_s=None,black=None,white=None) for p in names);self.refresh()
        except (OSError,ValueError) as e:messagebox.showerror("Photos",str(e),parent=self)
    def edit_photo(self):
        selection=self.photos.selection()
        if selection:
            i=int(selection[0]);d=PhotoDialog(self,self.obj["photos"][i],self.base)
            if d.result is not None:self.obj["photos"][i]=d.result;self.refresh()
    def create_model(self):
        dialog=ModelDialog(self)
        if dialog.result is None:return
        path=filedialog.asksaveasfilename(parent=self,initialdir=str(self.base),defaultextension=".json",filetypes=[("JSON","*.json")])
        if not path:return
        try:
            p=Path(path).resolve()
            if not p.is_relative_to(self.base):raise ValueError("save model within configuration folder")
            write_json(p,dialog.result)
            if messagebox.askyesno("Model","Model saved. Apply to all photos only if the same known intrinsics describe each raster?",parent=self):
                for row in self.obj["photos"]:row["model"]=p.relative_to(self.base).as_posix()
                self.refresh()
        except (ValueError,OSError) as e:messagebox.showerror("Model",str(e),parent=self)
    def common_model(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[("JSON","*.json")])
        if not path:return
        try:
            model=relative_file(self.base,path)
            if messagebox.askyesno("Common model","Use this same optical model for every selected photo? Confirm it describes each raster and, if supplied, its prior orientation.",parent=self):
                for p in self.obj["photos"]:p["model"]=model
                self.refresh()
        except (OSError,ValueError) as e:messagebox.showerror("Model",str(e),parent=self)
    def remove_photo(self):
        s=self.photos.selection()
        if s:del self.obj["photos"][int(s[0])];self.refresh()
    def sort_photos(self):
        try:self.obj["photos"].sort(key=lambda p:_utc(p["utc_mid"]));self.refresh()
        except (ValueError,TypeError) as e:messagebox.showerror("Sort","Set every UTC first.",parent=self)
    def add_target(self):
        if len(self.obj["targets"])>=16:return
        d=TargetDialog(self)
        if d.result is not None:self.obj["targets"].append(d.result);self.refresh()
    def edit_target(self):
        s=self.targets.selection()
        if s:
            i=int(s[0]);d=TargetDialog(self,self.obj["targets"][i])
            if d.result is not None:self.obj["targets"][i]=d.result;self.refresh()
    def remove_target(self):
        s=self.targets.selection()
        if s:del self.obj["targets"][int(s[0])];self.refresh()
    def configuration(self):
        r=deepcopy(self.obj)
        r["site"]={k:float(self.vars[k].get()) for k in ("latitude_deg","longitude_deg","height_m")}
        r["gate_px"]=float(self.vars["gate_px"].get());r["gaia"]=self.gaia.get();r["allow_prediction"]=self.eop.get()
        for k in ("catalog","manifest","labels"):r[k]=self.vars[k].get().strip() or None
        return check_configuration(r,self.base)
    def save(self):
        try:
            obj=self.configuration();write_json(self.output,obj)
            self.callback(str(self.output));self.destroy()
        except (OSError,ValueError,TypeError,KeyError,ImportError) as e:messagebox.showerror("Save configuration",str(e),parent=self)
