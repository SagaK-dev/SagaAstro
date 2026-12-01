"""Local recorded export window. No Tk calls from the worker."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
from uuid import uuid4

class VideoExportWindow(tk.Toplevel):
    def __init__(self,parent):
        super().__init__(parent)
        self.title("SagaAstro — Annotated video export");self.geometry("740x430")
        self.pending=False;self.result=Queue(1)
        self.source=tk.StringVar();self.session=tk.StringVar();self.output=tk.StringVar()
        self.mode=tk.StringVar(value="CFR AVI");self.start_frame=tk.StringVar();self.end_frame=tk.StringVar()
        self.event=tk.StringVar();self.fps=tk.StringVar();self.status=tk.StringVar(value="Select original video and completed session")
        for text,var,folder in (("Original video",self.source,False),("Session folder",self.session,True),("Output parent",self.output,True)):
            row=ttk.Frame(self);row.pack(fill="x",padx=12,pady=5)
            ttk.Label(row,text=text,width=16).pack(side="left");ttk.Entry(row,textvariable=var).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Browse",command=lambda v=var,d=folder:self.browse(v,d)).pack(side="left",padx=3)
        row=ttk.Frame(self);row.pack(pady=5)
        ttk.Label(row,text="Export timing").pack(side="left")
        ttk.Combobox(row,textvariable=self.mode,values=("CFR AVI","VFR MKV"),state="readonly",width=12).pack(side="left",padx=4)
        for label,var in (("Start",self.start_frame),("End exclusive",self.end_frame),("CFR FPS",self.fps)):
            ttk.Label(row,text=label).pack(side="left",padx=3);ttk.Entry(row,textvariable=var,width=8).pack(side="left")
        row=ttk.Frame(self);row.pack(fill="x",padx=12,pady=5)
        ttk.Label(row,text="Event ID (optional)").pack(side="left")
        ttk.Entry(row,textvariable=self.event).pack(side="left",fill="x",expand=True)
        ttk.Label(self,text="Blank range = analyzed range. Event ID replaces range. VFR requires exact 1 ms relative PTS.").pack(pady=6)
        ttk.Label(self,text="No audio; diagnostic candidates only, not confirmed meteors.").pack()
        self.button=ttk.Button(self,text="Export and verify",command=self.start);self.button.pack(pady=8)
        ttk.Label(self,textvariable=self.status,wraplength=700).pack(pady=4,padx=12)
        self.protocol("WM_DELETE_WINDOW",self.close)
    def browse(self,var,folder):
        value=filedialog.askdirectory(parent=self) if folder else filedialog.askopenfilename(parent=self)
        if value:var.set(value)
    def start(self):
        if self.pending:return
        try:
            from .video_input import video_path
            source=video_path(self.source.get())
            if not self.session.get() or not self.output.get():raise ValueError("session and output parent required")
            session=Path(self.session.get());parent=Path(self.output.get())
            if not session.is_dir() or not parent.is_dir():raise ValueError("select existing directories")
            mode=self.mode.get()
            if mode not in ("CFR AVI","VFR MKV"):raise ValueError("invalid export mode")
            start=int(self.start_frame.get()) if self.start_frame.get().strip() else None
            end=int(self.end_frame.get()) if self.end_frame.get().strip() else None
            fps=float(self.fps.get()) if self.fps.get().strip() else None
            event=self.event.get().strip() or None
            if event and (start is not None or end is not None):raise ValueError("event and explicit range are mutually exclusive")
            if mode=="VFR MKV" and fps is not None:raise ValueError("VFR does not accept an output FPS")
            target=parent/("video-export-"+uuid4().hex)
        except (OSError,ValueError) as e:messagebox.showerror("Video export",str(e),parent=self);return
        self.pending=True;self.button.configure(state="disabled");self.status.set("Exporting local video and checking output…")
        def work():
            try:
                if mode=="VFR MKV":
                    from .video_vfr import export_vfr,verify_vfr
                    report=export_vfr(source,session,target,start=start,end=end,event_id=event)
                    check=verify_vfr(target,source,session)
                else:
                    from .video_overlay import export_overlay,verify_export
                    report=export_overlay(source,session,target,start=start,end=end,event_id=event,fps=fps)
                    check=verify_export(target,source,session)
                self.result.put((target,report,check,None))
            except Exception as e:self.result.put((None,None,None,str(e)))
        Thread(target=work,daemon=True).start();self.after(100,self.poll)
    def poll(self):
        try:target,r,check,error=self.result.get_nowait()
        except Empty:self.after(100,self.poll);return
        self.pending=False;self.button.configure(state="normal")
        if error:self.status.set("Failed: "+error);return
        self.status.set(f"{r['output_frames']} frames; {check['status']}\n{target}")
    def close(self):
        if self.pending:messagebox.showinfo("Video export","Local export is still active.",parent=self);return
        self.destroy()
