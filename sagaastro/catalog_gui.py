"""Read-only local catalog browser; no remote downloads or implied license approval."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from queue import Queue,Empty
from threading import Thread

class CatalogWindow(tk.Toplevel):
    def __init__(self,parent):
        super().__init__(parent)
        self.title("SagaAstro — Local catalog browser");self.geometry("860x560")
        self.pending=False;self.result=Queue(1)
        self.catalog=tk.StringVar();self.manifest=tk.StringVar();self.labels=tk.StringVar();self.query=tk.StringVar();self.gaia=tk.BooleanVar()
        self.status=tk.StringVar(value="Select catalog and manifest; names optional")
        for label,var in (("Catalog CSV",self.catalog),("Manifest JSON",self.manifest),("Names/segments JSON",self.labels)):
            row=ttk.Frame(self);row.pack(fill="x",padx=10,pady=4)
            ttk.Label(row,text=label,width=20).pack(side="left");ttk.Entry(row,textvariable=var).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Browse",command=lambda v=var:self.choose(v)).pack(side="left",padx=4)
        row=ttk.Frame(self);row.pack(fill="x",padx=10,pady=4)
        ttk.Checkbutton(row,text="Gaia DR3",variable=self.gaia).pack(side="left")
        ttk.Label(row,text="ID/name search").pack(side="left",padx=4)
        ttk.Entry(row,textvariable=self.query).pack(side="left",fill="x",expand=True)
        self.button=ttk.Button(row,text="Validate / search",command=self.start);self.button.pack(side="left",padx=4)
        self.table=ttk.Treeview(self,columns=("id","name","ra","dec","mag"),show="headings")
        for col,heading,w in (("id","Catalog ID",145),("name","Display name",210),("ra","RA (deg)",120),("dec","Dec (deg)",120),("mag","Magnitude",95)):
            self.table.heading(col,text=heading);self.table.column(col,width=w)
        self.table.pack(fill="both",expand=True,padx=10,pady=6)
        ttk.Label(self,textvariable=self.status,wraplength=820).pack(padx=10,pady=4)
        ttk.Label(self,text="Catalog bytes and declared metadata only; rights and scientific accuracy are not independently verified.").pack(pady=4)
        self.protocol("WM_DELETE_WINDOW",self.close)
    def choose(self,var):
        p=filedialog.askopenfilename(parent=self)
        if p:var.set(p)
    def start(self):
        if self.pending:return
        if not self.catalog.get().strip() or not self.manifest.get().strip():
            messagebox.showerror("Catalog","Catalog and manifest required.",parent=self);return
        catalog,manifest=Path(self.catalog.get()),Path(self.manifest.get())
        labels=Path(self.labels.get()) if self.labels.get().strip() else None
        query=self.query.get();gaia=self.gaia.get()
        self.pending=True;self.button.configure(state="disabled");self.status.set("Validating local catalog…")
        self.table.delete(*self.table.get_children())
        def work():
            try:
                from .catalog_manage import inspect_catalog
                self.result.put((inspect_catalog(catalog,manifest,labels,gaia=gaia,query=query),None))
            except Exception as e:self.result.put((None,str(e)))
        Thread(target=work,daemon=True).start();self.after(50,self.poll)
    def poll(self):
        try:r,error=self.result.get_nowait()
        except Empty:self.after(50,self.poll);return
        self.pending=False;self.button.configure(state="normal")
        if error:self.status.set("Failed: "+error);return
        for s in r["results"]:
            self.table.insert("","end",values=(s["id"],s["name"] or "—",f"{s['ra_deg']:.6f}",f"{s['dec_deg']:.6f}",s["magnitude"] if s["magnitude"] is not None else "—"))
        self.status.set(f"{r['rows_total']} catalog rows; {r['named_count']} named; {r['segments_count']} segments; showing {len(r['results'])}/{r['matched_count']} matches. Rights unverified.")
    def close(self):
        if self.pending:messagebox.showinfo("Catalog","Local read is active.",parent=self);return
        self.destroy()
