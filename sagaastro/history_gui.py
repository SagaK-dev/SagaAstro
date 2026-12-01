"""Local history window. Slow inspection runs outside the Tk thread."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
from .history import scan_sessions,inspect_session

class HistoryWindow(tk.Toplevel):
    def __init__(self,parent,directory):
        super().__init__(parent)
        self.title("SagaAstro — local observation history")
        self.geometry("760x460")
        self.directory=Path(directory)
        self.pending=False
        self.results=Queue(maxsize=1)
        self.status=tk.StringVar(value="Select a session to verify")
        self.rows=[]
        self.table=ttk.Treeview(self,columns=("state","frames","events"),show="tree headings",selectmode="browse")
        for key,title,width in (("#0","Session",240),("state","Completion",220),("frames","Frames",80),("events","Events",80)):
            self.table.heading(key,text=title);self.table.column(key,width=width)
        self.table.pack(fill="both",expand=True,padx=12,pady=8)
        self.table.bind("<<TreeviewSelect>>",lambda e:self.details.delete("1.0","end"))
        tools=ttk.Frame(self);tools.pack(fill="x",padx=12)
        self.refresh_button=ttk.Button(tools,text="Refresh",command=self.refresh);self.refresh_button.pack(side="left")
        self.verify_button=ttk.Button(tools,text="Verify selected",command=self.verify_selected);self.verify_button.pack(side="left",padx=8)
        self.export_button=ttk.Button(tools,text="Export recorded CSV",command=self.export_selected);self.export_button.pack(side="left",padx=4)
        self.classify_button=ttk.Button(tools,text="Classify tracks",command=self.classify_selected);self.classify_button.pack(side="left",padx=4)
        ttk.Label(tools,textvariable=self.status).pack(side="left",padx=8)
        self.details=tk.Text(self,height=9,wrap="word")
        self.details.pack(fill="both",padx=12,pady=8)
        self.refresh()
    def _start(self,kind,func):
        if self.pending:return
        self.pending=True
        self.refresh_button.config(state="disabled");self.verify_button.config(state="disabled");self.export_button.config(state="disabled");self.classify_button.config(state="disabled")
        self.status.set("Reading local data…")
        def work():
            try:self.results.put((kind,func(),None))
            except Exception as e:self.results.put((kind,None,str(e)))
        Thread(target=work,daemon=True).start()
        self.after(50,self._poll)
    def _poll(self):
        try:kind,result,error=self.results.get_nowait()
        except Empty:
            self.after(50,self._poll);return
        self.pending=False
        self.refresh_button.config(state="normal");self.verify_button.config(state="normal");self.export_button.config(state="normal");self.classify_button.config(state="normal")
        if error:
            self.status.set("Read failed")
            self.details.delete("1.0","end");self.details.insert("end",error);return
        if kind=="scan":
            self.rows=result["sessions"]
            self.table.delete(*self.table.get_children())
            for i,row in enumerate(self.rows):
                self.table.insert("","end",iid=str(i),text=row["name"],
                    values=(row["completion"],row.get("processed_frames"),row.get("events")))
            self.status.set(f"{len(self.rows)} sessions"+(" (scan limited)" if result["truncated"] else ""))
        elif kind=="classify":
            self.details.delete("1.0","end")
            self.details.insert("end","Provisional morphology candidates only; not confirmed objects.\n")
            self.details.insert("end",str(result["counts"])+"\n")
            for row in result["tracks"][:100]:
                self.details.insert("end",f"T{row['track_id']} | {row['candidate']} | frames {row['start_frame']}–{row['last_frame']} | {row['abstention_reasons']}\n")
            self.status.set(f"Exported {result['track_count']} tracks; showing first 100")
        elif kind=="export":
            self.status.set(f"Exported {len(result['events'])} candidate events (not confirmed meteors)")
        else:
            name,report=result
            self.details.delete("1.0","end")
            self.details.insert("end",f"Session: {name}\nIntegrity: {report['integrity']['status']}\n")
            for e in report["integrity"]["errors"]:self.details.insert("end",e+"\n")
            for e in report["events"]:
                self.details.insert("end",f"{e['event_id']} | frame {e['trigger_frame']} | source frame {e['trigger_source_frame']} | media ms {e['trigger_media_position_ms']} | {e['frames']} images | {e['termination']}\n")
            self.status.set("Verification finished; not scientific authentication")
    def classify_selected(self):
        if self.pending:return
        selected=self.table.selection()
        if not selected:return
        name=self.rows[int(selected[0])]["name"]
        output=filedialog.asksaveasfilename(parent=self,defaultextension=".json",filetypes=[("JSON","*.json")])
        if not output:return
        from .candidate_classification import write_classification
        self._start("classify",lambda:write_classification(self.directory/name,output))
    def export_selected(self):
        selected=self.table.selection()
        if not selected:return
        name=self.rows[int(selected[0])]["name"]
        output=filedialog.asksaveasfilename(parent=self,defaultextension=".csv",filetypes=[("CSV","*.csv")])
        if not output:return
        from .video_report import export_index
        self._start("export",lambda:export_index(self.directory/name,output))
    def refresh(self):
        self._start("scan",lambda:scan_sessions(self.directory))
    def verify_selected(self):
        selected=self.table.selection()
        if not selected:return
        name=self.rows[int(selected[0])]["name"]
        self._start("verify",lambda:(name,inspect_session(self.directory/name)))

def open_history(parent):
    path=filedialog.askdirectory(parent=parent,title="Select observation parent folder")
    if path:HistoryWindow(parent,path)
