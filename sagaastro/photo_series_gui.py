"""Desktop pair/stack entry point; explicit reference, local worker and preview."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
from uuid import uuid4

class PhotoSeriesWindow(tk.Toplevel):
    def __init__(self,parent):
        super().__init__(parent)
        self.title("SagaAstro — Photo pair / stack");self.geometry("760x620")
        self.pending=False;self.result=Queue(1);self.preview=None
        self.reference=tk.StringVar();self.output=tk.StringVar()
        self.mode=tk.StringVar(value="pair");self.method=tk.StringVar(value="similarity")
        self.status=tk.StringVar(value="Choose an explicit reference and comparison photos")
        self.moving=[]
        for label,value,chooser in (("Reference",self.reference,self.choose_reference),("Output parent",self.output,self.choose_parent)):
            row=ttk.Frame(self);row.pack(fill="x",padx=12,pady=4)
            ttk.Label(row,text=label,width=15).pack(side="left")
            ttk.Entry(row,textvariable=value).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Browse",command=chooser).pack(side="left",padx=3)
        ttk.Button(self,text="Select comparison photos",command=self.choose_moving).pack()
        self.listbox=tk.Listbox(self,height=4);self.listbox.pack(fill="x",padx=12,pady=4)
        row=ttk.Frame(self);row.pack(pady=4)
        for text,value,options in (("Operation",self.mode,("pair","stack")),("Association",self.method,("translation","similarity"))):
            ttk.Label(row,text=text).pack(side="left",padx=3)
            ttk.Combobox(row,textvariable=value,values=options,state="readonly",width=13).pack(side="left",padx=3)
        self.normalize=tk.BooleanVar(value=False);self.clip=tk.BooleanVar(value=False)
        ttk.Checkbutton(self,text="Stack: relative gain / offset correction",variable=self.normalize).pack()
        ttk.Checkbutton(self,text="Stack: reject outliers (>=5 frames, sigma=3)",variable=self.clip).pack()
        self.button=ttk.Button(self,text="Run local analysis",command=self.start);self.button.pack(pady=4)
        ttk.Label(self,textvariable=self.status,wraplength=710).pack(padx=10,pady=4)
        self.image_label=ttk.Label(self);self.image_label.pack(expand=True)
        ttk.Label(self,text="Tentative associations only; no confirmed object identity or photometry.").pack(pady=8)
        self.protocol("WM_DELETE_WINDOW",self.close);self.transient(parent)

    def choose_reference(self):
        p=filedialog.askopenfilename(parent=self)
        if p:self.reference.set(p)
    def choose_parent(self):
        p=filedialog.askdirectory(parent=self)
        if p:self.output.set(p)
    def choose_moving(self):
        paths=filedialog.askopenfilenames(parent=self)
        if paths:self.set_moving(paths)
    def set_moving(self,paths):
        self.moving=[str(p) for p in paths]
        self.listbox.delete(0,"end")
        for p in self.moving:self.listbox.insert("end",Path(p).name)
    def start(self):
        if self.pending:return
        try:
            mode,method=self.mode.get(),self.method.get()
            normalize=self.normalize.get();clip_sigma=3. if self.clip.get() else None
            if mode=="pair" and (normalize or clip_sigma is not None):raise ValueError("correction controls apply to stack only")
            if mode not in ("pair","stack") or method not in ("translation","similarity"):raise ValueError("invalid operation")
            if not self.reference.get() or not self.output.get():raise ValueError("reference and output parent required")
            paths=[Path(self.reference.get()),*(Path(p) for p in self.moving)]
            if (mode=="pair" and len(paths)!=2) or not 2<=len(paths)<=16 or len({p.resolve() for p in paths})!=len(paths):
                raise ValueError("pair needs 2; stack needs 2–16 distinct photos")
            parent=Path(self.output.get())
            if not parent.is_dir():raise ValueError("output parent must exist")
            target=parent/(mode+"-"+uuid4().hex)
        except (ValueError,OSError) as e:messagebox.showerror("Photo series",str(e),parent=self);return
        self.pending=True;self.button.configure(state="disabled");self.status.set("Analyzing locally…")
        def work():
            try:
                if mode=="pair":
                    from .photo_registration import compare_photos,verify_pair
                    r=compare_photos(paths[0],paths[1],None,target,auto_method=method)
                    check=verify_pair(target,*paths)
                    summary=f"{len(r['difference']['candidates'])} change candidates"
                    preview=target/"positive.png"
                else:
                    from .photo_stack import stack_photos,verify_stack
                    r=stack_photos(paths,target,method=method,normalize=normalize,clip_sigma=clip_sigma);check=verify_stack(target,paths)
                    summary=f"{len(r['inputs'])} aligned photos; coverage {r['coverage_min']}–{r['coverage_max']}"
                    preview=target/"mean.png"
                self.result.put((target,preview,summary,check["status"],None))
            except Exception as e:self.result.put((None,None,None,None,str(e)))
        Thread(target=work,daemon=True).start();self.after(100,self.poll)
    def poll(self):
        try:target,preview,summary,status,error=self.result.get_nowait()
        except Empty:self.after(100,self.poll);return
        self.pending=False;self.button.configure(state="normal")
        if error:self.status.set("Failed: "+error);return
        self.status.set(f"{summary}; {status}\n{target}")
        try:
            from PIL import Image,ImageTk
            with Image.open(preview) as img:
                img.thumbnail((700,300));self.preview=ImageTk.PhotoImage(img)
            self.image_label.configure(image=self.preview)
        except Exception as e:self.status.set(self.status.get()+"\nPreview unavailable: "+str(e))
    def close(self):
        if self.pending:messagebox.showinfo("Photo series","Wait for local analysis to finish.",parent=self);return
        self.destroy()
