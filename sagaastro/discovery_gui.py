"""Multi-photo discovery browser; user selects which patterns to draw."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
from .events import write_json
from .verify import strict_json

class DiscoveryWindow(tk.Toplevel):
    def __init__(self,parent):
        super().__init__(parent);self.title("SagaAstro — Discover stars / constellations / satellites");self.geometry("1050x860")
        self.pending=False;self.results=Queue(1);self.photos=[];self.frames=[];self.preview=None
        self.status=tk.StringVar(value="Choose photos, local catalog, approximate date/time window and observing location.")
        self.vars={k:tk.StringVar() for k in ("catalog","manifest","labels","satellites","latitude","longitude","height","start","end","azimuth","fov")}
        self.vars["height"].set("0")
        self.direction=tk.StringVar(value="Unknown");self.allow_prediction=tk.BooleanVar(value=False)
        files=ttk.LabelFrame(self,text="Photos and local reference data");files.pack(fill="x",padx=8,pady=3)
        self.photo_names=tk.StringVar(value="No photos")
        row=ttk.Frame(files);row.pack(fill="x",padx=4)
        ttk.Button(row,text="Choose 1–8 photos",command=self.choose_photos).pack(side="left")
        ttk.Label(row,textvariable=self.photo_names,wraplength=780).pack(side="left",padx=5)
        for k,label in (("catalog","Star CSV"),("manifest","Manifest JSON"),("labels","Names / constellation lines"),("satellites","Local TLE list JSON (optional)")):
            row=ttk.Frame(files);row.pack(fill="x",padx=4,pady=2)
            ttk.Label(row,text=label,width=27).pack(side="left");ttk.Entry(row,textvariable=self.vars[k]).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Browse",command=lambda k=k:self.choose_file(k)).pack(side="left",padx=4)
        ttk.Button(files,text="Import local HYG / Western catalog",command=self.import_catalog).pack(pady=3)
        hints=ttk.LabelFrame(self,text="Approximate observation conditions (applied to selected photos)");hints.pack(fill="x",padx=8,pady=3)
        for i,(k,label) in enumerate((("latitude","Latitude °"),("longitude","Longitude °"),("height","Elevation m"),("fov","Horizontal FOV ° (optional)"))):
            ttk.Label(hints,text=label).grid(row=0,column=i*2,padx=3);ttk.Entry(hints,textvariable=self.vars[k],width=10).grid(row=0,column=i*2+1,padx=3)
        for i,(k,label) in enumerate((("start","Earliest time + offset"),("end","Latest time + offset"))):
            ttk.Label(hints,text=label).grid(row=1+i,column=0,columnspan=2,sticky="w",padx=3)
            ttk.Entry(hints,textvariable=self.vars[k],width=39).grid(row=1+i,column=2,columnspan=3,sticky="w",padx=3,pady=2)
        ttk.Label(hints,text="Direction").grid(row=1,column=5)
        ttk.Combobox(hints,textvariable=self.direction,values=("Unknown","N","NE","E","SE","S","SW","W","NW"),state="readonly",width=8).grid(row=1,column=6)
        ttk.Checkbutton(hints,text="Allow bundled EOP prediction",variable=self.allow_prediction).grid(row=2,column=5,columnspan=3)
        ttk.Label(hints,text="Example: 2020-01-01T20:00:00+09:00. A date range is a hint, not a satellite observation time.").grid(row=3,column=0,columnspan=8)
        row=ttk.Frame(self);row.pack(fill="x",padx=8,pady=4)
        self.run=ttk.Button(row,text="Discover candidates",command=self.start);self.run.pack(side="left",padx=4)
        self.frame=tk.StringVar();self.frame_box=ttk.Combobox(row,textvariable=self.frame,state="readonly",width=37);self.frame_box.pack(side="left",padx=4)
        self.frame_box.bind("<<ComboboxSelected>>",lambda e:self.populate())
        self.filter=tk.StringVar(value="ALL");f=ttk.Combobox(row,textvariable=self.filter,values=("ALL","STAR","CONSTELLATION","BODY","SATELLITE"),state="readonly",width=16);f.pack(side="left")
        f.bind("<<ComboboxSelected>>",lambda e:self.populate())
        ttk.Button(row,text="Clear highlights",command=self.clear).pack(side="left",padx=4)
        ttk.Button(row,text="Save selected overlay",command=self.save).pack(side="left",padx=4)
        area=ttk.Frame(self);area.pack(fill="both",expand=True,padx=8,pady=4)
        self.table=ttk.Treeview(area,columns=("name","kind","status"),show="headings",selectmode="extended",height=14)
        for k,label,w in (("name","Name",150),("kind","Kind",100),("status","Evidence status",220)):
            self.table.heading(k,text=label);self.table.column(k,width=w)
        scroll=ttk.Scrollbar(area,orient="vertical",command=self.table.yview);self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side="left",fill="y");scroll.pack(side="left",fill="y")
        self.picture=ttk.Label(area);self.picture.pack(side="left",fill="both",expand=True,padx=4)
        self.table.bind("<<TreeviewSelect>>",lambda e:self.render())
        ttk.Label(self,textvariable=self.status,wraplength=1010).pack(padx=8,pady=4)
        ttk.Label(self,text="Blue: predicted positions/constellation chords. Yellow: detected point candidates. Ctrl/Shift selects multiple. No confirmed identity.").pack(pady=3)
        self.protocol("WM_DELETE_WINDOW",self.close)
    def choose_photos(self):
        if self.pending:return
        p=filedialog.askopenfilenames(parent=self,filetypes=[("Photos","*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.webp")])
        if not p:return
        if len(p)>8:messagebox.showerror("Photos","Select at most 8 photos.",parent=self);return
        self.photos=list(map(Path,p));self.photo_names.set(", ".join(x.name for x in self.photos))
    def choose_file(self,k):
        if self.pending:return
        p=filedialog.askopenfilename(parent=self)
        if p:self.vars[k].set(p)
    def import_catalog(self):
        if self.pending:return
        hyg=filedialog.askopenfilename(parent=self,title="Select downloaded HYG v4.1 CSV")
        if not hyg:return
        western=filedialog.askopenfilename(parent=self,title="Optional downloaded Western index.json (Cancel skips)")
        folder=filedialog.askdirectory(parent=self,title="Choose output parent")
        if not folder:return
        from uuid import uuid4
        target=Path(folder)/("discovery-catalog-"+uuid4().hex)
        self.pending=True;self.run.configure(state="disabled");self.status.set("Importing local reference data…")
        def work():
            try:
                from .discovery_catalog import import_hyg
                import_hyg(hyg,target,western=western or None);self.results.put(("catalog",target,None))
            except Exception as e:self.results.put(("catalog",None,str(e)))
        Thread(target=work,daemon=True).start();self.after(100,self.poll)
    def start(self):
        if self.pending:return
        try:
            if not 1<=len(self.photos)<=8:raise ValueError("select photos first")
            v={k:x.get().strip() for k,x in self.vars.items()}
            if not v["catalog"] or not v["manifest"]:raise ValueError("local catalog and manifest required")
            opts=dict(latitude_deg=float(v["latitude"]),longitude_deg=float(v["longitude"]),height_m=float(v["height"]),
                start_utc=v["start"],end_utc=v["end"],horizontal_fov=float(v["fov"]) if v["fov"] else None,
                azimuth_deg={"Unknown":None,"N":0,"NE":45,"E":90,"SE":135,"S":180,"SW":225,"W":270,"NW":315}[self.direction.get()],
                allow_prediction=self.allow_prediction.get())
            paths=list(self.photos)
        except (ValueError,KeyError) as e:messagebox.showerror("Discovery",str(e),parent=self);return
        self.pending=True;self.run.configure(state="disabled");self.frames=[];self.table.delete(*self.table.get_children());self.picture.configure(image="");self.preview=None
        self.status.set("Local discovery running…")
        def work():
            try:
                from .catalog import load_catalog
                from .sky_labels import load_labels
                from .discovery_series import discover_series
                cat=load_catalog(v["catalog"],v["manifest"]);labels=load_labels(v["labels"],cat) if v["labels"] else None
                sats=[]
                if v["satellites"]:
                    with Path(v["satellites"]).open("rb") as h:raw=h.read(65537)
                    if len(raw)>65536:raise ValueError("TLE list exceeds byte limit")
                    sats=strict_json(raw)
                    if not isinstance(sats,list):raise ValueError("TLE list must be an array")
                result=discover_series([(p,dict(opts)) for p in paths],cat,labels,satellites=sats)
                self.results.put(("photos",result,None))
            except Exception as e:self.results.put(("photos",None,str(e)))
        Thread(target=work,daemon=True).start();self.after(100,self.poll)
    def poll(self):
        try:kind,data,error=self.results.get_nowait()
        except Empty:self.after(100,self.poll);return
        self.pending=False;self.run.configure(state="normal")
        if error:self.status.set("Failed: "+error);return
        if kind=="catalog":
            for k,name in (("catalog","stars.csv"),("manifest","manifest.json"),("labels","labels.json")):self.vars[k].set(str(data/name))
            self.status.set("Local catalog imported; attribution and source hashes retained.");return
        self.frames=data;names=[f"{i+1}: {r['source']}" for i,(_,r) in enumerate(data)]
        self.frame_box.configure(values=names);self.frame_box.current(0);self.populate()
    def current(self):
        i=self.frame_box.current()
        return self.frames[i] if 0<=i<len(self.frames) else None
    def populate(self):
        self.table.delete(*self.table.get_children());current=self.current()
        if current is None:return
        _,r=current;kind=self.filter.get()
        for i,row in enumerate(r["items"]):
            if kind=="ALL" or row["kind"]==kind:self.table.insert("","end",iid=str(i),values=(row["name"],row["kind"],row["status"]))
        recovery=r.get("series_recovery",{}).get("status")
        suffix=f" | Cross-photo: {recovery}" if recovery else ""
        self.status.set(f"{r['source']}: {r['status']} | {len(r['items'])} entries | {len(r['sample_utc'])} sampled times (not continuous)."+suffix)
        self.render()
    def clear(self):
        self.table.selection_remove(*self.table.selection());self.render()
    def selected(self):
        current=self.current()
        return [current[1]["items"][int(i)]["key"] for i in self.table.selection()] if current else []
    def render(self):
        current=self.current()
        if current is None:return
        from .discovery import render_selection
        from PIL import Image,ImageTk
        import cv2
        image,r=current;out=render_selection(image,r,self.selected())
        im=Image.fromarray(cv2.cvtColor(out,cv2.COLOR_BGR2RGB));im.thumbnail((550,450))
        self.preview=ImageTk.PhotoImage(im);self.picture.configure(image=self.preview)
    def save(self):
        current=self.current()
        if current is None or self.pending:return
        folder=filedialog.askdirectory(parent=self)
        if not folder:return
        try:
            from .discovery import render_selection
            from uuid import uuid4
            from hashlib import sha256
            import cv2
            image,r=current;keys=self.selected();out=render_selection(image,r,keys)
            ok,encoded=cv2.imencode(".png",out)
            if not ok:raise ValueError("overlay encoding failed")
            data=encoded.tobytes();target=Path(folder)/("discovery-"+uuid4().hex);target.mkdir()
            (target/"selected.png").write_bytes(data)
            write_json(target/"report.json",dict(report=r,selected_keys=keys,overlay_sha256=sha256(data).hexdigest()))
            self.status.set("Saved "+str(target))
        except (OSError,ValueError) as e:messagebox.showerror("Export",str(e),parent=self)
    def close(self):
        if self.pending:messagebox.showinfo("Discovery","Local work is active.",parent=self);return
        self.destroy()
