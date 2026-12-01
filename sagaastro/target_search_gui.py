"""Primary photo target search desktop workflow with explicit metadata."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
from uuid import uuid4
import json

class TargetSearchWindow(tk.Toplevel):
    def __init__(self,parent):
        super().__init__(parent);self.title("SagaAstro — Search targets in multiple photos");self.geometry("900x720")
        self.pending=False;self.results=Queue(1);self.preview=None;self.report=None;self.target=None
        self.config=tk.StringVar();self.output=tk.StringVar();self.status=tk.StringVar(value="Select or create a search configuration; explicit UTC is required")
        for label,var,folder in (("Search JSON",self.config,False),("Output parent",self.output,True)):
            row=ttk.Frame(self);row.pack(fill="x",padx=12,pady=4)
            ttk.Label(row,text=label,width=16).pack(side="left");ttk.Entry(row,textvariable=var).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Browse",command=lambda v=var,f=folder:self.choose(v,f)).pack(side="left",padx=4)
        tools=ttk.Frame(self);tools.pack(pady=4)
        ttk.Button(tools,text="Build configuration",command=self.build_config).pack(side="left",padx=3)
        ttk.Button(tools,text="Edit / save copy",command=lambda:self.build_config(edit=True)).pack(side="left",padx=3)
        ttk.Button(tools,text="Blank JSON",command=self.create_config).pack(side="left",padx=3)
        self.run_button=ttk.Button(tools,text="Search targets",command=self.start);self.run_button.pack(side="left",padx=3)
        ttk.Label(self,text="Build or load a configuration with actual site, UTC midpoint, exposure, model, catalog and target IDs/TLE.").pack()
        self.table=ttk.Treeview(self,columns=("target","photo","status","feature","alignment"),show="headings",height=8)
        for col,label,width in (("target","Target",165),("photo","Photo",155),("status","Status",200),("feature","Feature",75),("alignment","Alignment",245)):
            self.table.heading(col,text=label);self.table.column(col,width=width)
        self.table.pack(fill="x",padx=12,pady=5);self.table.bind("<<TreeviewSelect>>",self.show_photo)
        ttk.Label(self,textvariable=self.status,wraplength=860).pack(pady=4)
        self.image_label=ttk.Label(self);self.image_label.pack(expand=True)
        ttk.Label(self,text="Predicted positions and geometric candidates only — no confirmed identity.").pack(pady=6)
        self.protocol("WM_DELETE_WINDOW",self.close)
    def choose(self,var,folder):
        p=filedialog.askdirectory(parent=self) if folder else filedialog.askopenfilename(parent=self,filetypes=[("JSON","*.json")])
        if p:var.set(p)
    def build_config(self,edit=False):
        if self.pending:return
        try:
            from .target_config_gui import TargetConfigWindow
            from .target_search import read_config
            initial=None;source=None
            if edit:
                if not self.config.get().strip():raise ValueError("select existing configuration first")
                source=Path(self.config.get()).resolve(strict=True);initial,_=read_config(source)
            path=filedialog.asksaveasfilename(parent=self,defaultextension=".json",filetypes=[("JSON","*.json")],initialdir=str(source.parent) if source else None)
            if not path:return
            output=Path(path).resolve()
            if output.exists():raise ValueError("choose a new configuration file, no overwrite")
            if source is not None and source.parent!=output.parent:raise ValueError("save copy in same folder so relative paths are preserved")
            TargetConfigWindow(self,output,self.config.set,initial)
        except (ValueError,OSError,TypeError,KeyError,ImportError) as e:messagebox.showerror("Configuration",str(e),parent=self)
    def create_config(self):
        if self.pending:return
        files=filedialog.askopenfilenames(parent=self,title="Select 2–16 local photos in UTC order")
        if not files:return
        path=filedialog.asksaveasfilename(parent=self,defaultextension=".json",filetypes=[("JSON","*.json")])
        if not path:return
        try:
            from .events import write_json
            base=Path(path).resolve().parent;photos=[]
            if not 2<=len(files)<=16:raise ValueError("select 2–16 photos")
            for f in files:
                p=Path(f).resolve()
                if not p.is_relative_to(base):raise ValueError("place config in a common parent of photo and calibration files")
                photos.append(dict(file=p.relative_to(base).as_posix(),model=None,utc_mid=None,exposure_s=None,black=None,white=None))
            obj=dict(format_version=1,site=dict(latitude_deg=None,longitude_deg=None,height_m=None),catalog=None,manifest=None,labels=None,
                gaia=False,allow_prediction=False,gate_px=5,targets=[],photos=photos)
            write_json(path,obj);self.config.set(path)
            self.status.set("Blank configuration created. Edit the JSON; unknown metadata was not guessed.")
        except (OSError,ValueError) as e:messagebox.showerror("Configuration",str(e),parent=self)
    def start(self):
        if self.pending:return
        try:
            if not self.config.get().strip() or not self.output.get().strip():raise ValueError("select config and output parent")
            config=Path(self.config.get());parent=Path(self.output.get())
            if not config.is_file() or not parent.is_dir():raise ValueError("select existing input/output paths")
            target=parent/("target-search-"+uuid4().hex)
        except (ValueError,OSError) as e:messagebox.showerror("Target search",str(e),parent=self);return
        self.pending=True;self.run_button.configure(state="disabled");self.status.set("Analyzing local photos…")
        self.table.delete(*self.table.get_children());self.preview=None;self.image_label.configure(image="")
        def work():
            try:
                from .target_search import search,verify_search
                r=search(config,target);check=verify_search(config,target)
                self.results.put((target,r,check,None))
            except Exception as e:self.results.put((None,None,None,str(e)))
        Thread(target=work,daemon=True).start();self.after(100,self.poll)
    def poll(self):
        try:target,r,check,error=self.results.get_nowait()
        except Empty:self.after(100,self.poll);return
        self.pending=False;self.run_button.configure(state="normal")
        if error:self.status.set("Failed: "+error);return
        self.target,self.report=target,r
        for f in r["photos"]:
            for j,t in enumerate(f["targets"]):
                self.table.insert("","end",iid=f"{f['index']}:{j}",values=(t["name"],f["source"],t["status"],t["candidate"]["kind"] if t["candidate"] else "—",f["alignment"]))
        self.status.set(f"{len(r['photos'])} photos, {len(r['target_summary'])} targets; {check['status']}\n{target}")
        children=self.table.get_children()
        if children:self.table.selection_set(children[0]);self.show_photo()
    def show_photo(self,event=None):
        selected=self.table.selection()
        if not selected or self.report is None:return
        try:
            from PIL import Image,ImageTk
            index=int(selected[0].split(":")[0]);path=self.target/self.report["photos"][index]["overlay"]["file"]
            with Image.open(path) as im:
                im.thumbnail((860,330));self.preview=ImageTk.PhotoImage(im.copy())
            self.image_label.configure(image=self.preview)
        except Exception as e:self.status.set("Preview unavailable: "+str(e))
    def close(self):
        if self.pending:messagebox.showinfo("Target search","Local analysis is active.",parent=self);return
        self.destroy()
