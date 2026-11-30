"""Local photo analysis window; worker never touches Tk."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
from uuid import uuid4

class PhotoWindow(tk.Toplevel):
    def __init__(self,parent,snapshot=None):
        super().__init__(parent)
        self.title("SagaAstro — Analyze photo");self.geometry("760x620")
        self.snapshot=snapshot;self.result=Queue(1);self.pending=False;self.preview=None
        self.source=tk.StringVar();self.output=tk.StringVar();self.utc=tk.StringVar()
        self.black=tk.StringVar();self.white=tk.StringVar();self.status=tk.StringVar(value="Select a local photo")
        for label,value,chooser in (("Photo",self.source,self.choose_photo),("Output parent",self.output,self.choose_parent)):
            frame=ttk.Frame(self);frame.pack(fill="x",padx=12,pady=5)
            ttk.Label(frame,text=label,width=15).pack(side="left")
            ttk.Entry(frame,textvariable=value).pack(side="left",expand=True,fill="x")
            ttk.Button(frame,text="Browse",command=chooser).pack(side="left",padx=4)
        frame=ttk.Frame(self);frame.pack(fill="x",padx=12,pady=5)
        ttk.Label(frame,text="UTC / offset (optional)").pack(side="left")
        ttk.Entry(frame,textvariable=self.utc,width=32).pack(side="left",padx=4)
        frame=ttk.Frame(self);frame.pack(fill="x",padx=12,pady=5)
        for label,value in (("16-bit/FITS/RAW black",self.black),("white",self.white)):
            ttk.Label(frame,text=label).pack(side="left")
            ttk.Entry(frame,textvariable=value,width=10).pack(side="left",padx=4)
        self.tiles=tk.BooleanVar(value=False)
        ttk.Checkbutton(self,text='Native tiled analysis (local thresholds; up to 48 MP)',variable=self.tiles).pack()
        self.stitch=tk.BooleanVar(value=False)
        ttk.Checkbutton(self,text='Stitch connected long lines across native tiles',variable=self.stitch).pack()
        self.resize=tk.BooleanVar(value=False)
        ttk.Checkbutton(self,text="Large 8-bit photo: reduce analysis to <= 16 MP (pixel-only if resized)",variable=self.resize).pack()
        self.button=ttk.Button(self,text="Analyze photo",command=self.start);self.button.pack(pady=4)
        ttk.Label(self,textvariable=self.status,wraplength=710).pack(padx=12,pady=4)
        self.image_label=ttk.Label(self);self.image_label.pack(expand=True)
        ttk.Label(self,text="Point and line candidates only. No motion or confirmed meteor identity.").pack(pady=8)
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.transient(parent)
    def choose_photo(self):
        p=filedialog.askopenfilename(parent=self,filetypes=[("Photo","*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.webp *.fit *.fits *.fts *.heic *.heif *.dng *.cr2 *.cr3 *.nef *.arw *.raf *.orf *.rw2"),("All files","*")])
        if p:self.source.set(p)
    def choose_parent(self):
        p=filedialog.askdirectory(parent=self)
        if p:self.output.set(p)
    def start(self):
        if self.pending:return
        try:
            if not self.source.get() or not self.output.get():raise ValueError("photo and output parent required")
            from .photo_input import explicit_utc
            source=Path(self.source.get());parent=Path(self.output.get())
            if not parent.is_dir():raise ValueError("output parent must exist")
            target=parent/("photo-"+uuid4().hex)
            utc=explicit_utc(self.utc.get().strip() or None)
            black=float(self.black.get()) if self.black.get().strip() else None
            white=float(self.white.get()) if self.white.get().strip() else None
        except (OSError,ValueError) as e:messagebox.showerror("Photo settings",str(e),parent=self);return
        if self.tiles.get() and self.resize.get():
            messagebox.showerror('Photo settings','Choose tiled or resized analysis, not both.',parent=self);return
        stitch=self.stitch.get()
        if stitch and not self.tiles.get():
            messagebox.showerror('Photo settings','Stitch requires native tiles.',parent=self);return
        tile=1024 if self.tiles.get() else None
        limit=16_000_000 if self.resize.get() else None
        self.pending=True;self.button.configure(state="disabled");self.status.set("Analyzing local photo…")
        def work():
            try:
                from .photo import analyze_photo,verify_photo
                r=analyze_photo(source,target,utc=utc,black=black,white=white,snapshot=self.snapshot,analysis_max_pixels=limit,tile_size=tile,stitch=stitch)
                check=verify_photo(target,source)
                self.result.put((target,r,check,None))
            except Exception as e:self.result.put((None,None,None,str(e)))
        Thread(target=work,daemon=True).start()
        self.after(100,self.poll)
    def poll(self):
        try:target,r,check,error=self.result.get_nowait()
        except Empty:self.after(100,self.poll);return
        self.pending=False;self.button.configure(state="normal")
        if error:self.status.set("Failed: "+error);return
        self.status.set(f"{len(r['point_sources'])} points, {len(r['linear_features']['candidates'])} lines; {check['status']}\n{target}")
        try:
            from PIL import Image,ImageTk
            with Image.open(target/"overlay.png") as img:
                img.thumbnail((700,360))
                self.preview=ImageTk.PhotoImage(img)
            self.image_label.configure(image=self.preview)
        except Exception as e:self.status.set(self.status.get()+"\nPreview unavailable: "+str(e))
    def close(self):
        if self.pending:messagebox.showinfo("Photo analysis","Wait for the local analysis to finish.",parent=self);return
        self.destroy()
