"""Display a child observation's bounded local preview; no capture in Tk."""
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from time import monotonic
from io import BytesIO

class DashboardWindow(tk.Toplevel):
    def __init__(self,parent,session,child,stop_callback):
        super().__init__(parent)
        self.session=Path(session);self.child=child;self.stop_callback=stop_callback
        self.title("SagaAstro — Observation dashboard");self.geometry("1020x760")
        self.image=None;self.last_index=None;self.last_received=None;self.timer=None
        self.sky_window=None;self.sky_table=None;self.sky_list_status=None;self.sky_packet=None
        self.phase=tk.StringVar(value="Opening local input…")
        self.telemetry=tk.StringVar(value="No frame available")
        self.warning=tk.StringVar(value="Diagnostic preview only; no calibrated identity or exposure latency.")
        ttk.Label(self,textvariable=self.phase,wraplength=980).pack(pady=6)
        self.canvas=tk.Label(self,background="#111111");self.canvas.pack(fill="both",expand=True,padx=8,pady=4)
        ttk.Label(self,textvariable=self.telemetry,justify="left",wraplength=980).pack(padx=8,pady=4)
        ttk.Label(self,textvariable=self.warning,wraplength=980).pack(padx=8,pady=4)
        tools=ttk.Frame(self);tools.pack(pady=4)
        self.stop_button=ttk.Button(tools,text="Stop observation safely",command=self.stop_callback);self.stop_button.pack(side="left",padx=4)
        self.sky_button=ttk.Button(tools,text="Predicted objects",command=self.show_sky,state="disabled");self.sky_button.pack(side="left",padx=4)
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.timer=self.after(0,self.poll)
    def show_sky(self):
        if self.sky_window is not None and self.sky_window.winfo_exists():self.sky_window.lift();return
        self.sky_window=tk.Toplevel(self);self.sky_window.title("Predicted sky objects — not identified");self.sky_window.geometry("740x460")
        self.sky_list_status=tk.StringVar(value="No current prediction")
        ttk.Label(self.sky_window,textvariable=self.sky_list_status,wraplength=710).pack(padx=8,pady=6)
        self.sky_table=ttk.Treeview(self.sky_window,columns=("name","id","kind","x","y"),show="headings")
        for col,label,width in (("name","Display name",190),("id","Catalog ID",160),("kind","Kind",100),("x","Source X (px)",110),("y","Source Y (px)",110)):
            self.sky_table.heading(col,text=label);self.sky_table.column(col,width=width)
        self.sky_table.pack(fill="both",expand=True,padx=8,pady=4)
        ttk.Label(self.sky_window,text="Predicted positions only; not observed or calibrated. Names may be caller supplied.").pack(pady=6)
        self.refresh_sky_list()
    def refresh_sky_list(self):
        if self.sky_window is None or not self.sky_window.winfo_exists():return
        self.sky_table.delete(*self.sky_table.get_children())
        packet=self.sky_packet
        if packet is None:self.sky_list_status.set("No sky prediction in current preview");return
        frame,sky=packet
        rows=sky.get("visible_preview",[])
        for s in rows:
            x,y=s["pixel_xy"];self.sky_table.insert("","end",values=(s["name"],s["id"],s["kind"],f"{x:.2f}",f"{y:.2f}"))
        self.sky_list_status.set(f"Frame {frame}; {sky['status']}; {len(rows)}/{sky.get('visible_count',0)} visible predictions. UTC {sky.get('prediction_utc','—')}. {sky['time_basis']}")
    def close(self):
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        self.destroy()
    def poll(self):
        self.timer=None
        from .progress import read_progress
        from .live_preview import read_preview
        from .verify import _json
        code=self.child.poll()
        try:
            p=read_progress(self.session)
            expected=p["expected_frames"]
            suffix=f" / ~{expected}" if p["expected_basis"]=="BACKEND_REPORTED_UNVERIFIED" and expected is not None else f" / {expected}" if expected is not None else ""
            self.phase.set(f"{p['state']}: {p['processed_frames']}{suffix} processed")
        except (OSError,ValueError,TypeError,KeyError):pass
        try:
            r,jpeg=read_preview(self.session)
            updated=self.last_index!=r["index"]
            if updated:
                from PIL import Image,ImageTk
                with Image.open(BytesIO(jpeg)) as im:
                    if im.format!="JPEG" or im.size!=(r["width"],r["height"]):raise ValueError("preview geometry mismatch")
                    self.image=ImageTk.PhotoImage(im.convert("RGB"))
                self.canvas.configure(image=self.image)
                self.last_index=r["index"];self.last_received=monotonic()
            t=r["telemetry"]
            def mb(n):return f"{n/1048576:.1f} MiB" if n is not None else "unknown"
            fps=t["host_average_processing_fps"]
            self.telemetry.set(
                f"Frame {r['index']} | source {r['source_frame_index']} | generation {r['generation']} | candidates {r['candidate_count']} | tracks {r['track_assignments']}\n"
                f"Host avg FPS: {fps:.1f} | capture queue {t['capture_queue_depth']}/{t['capture_queue_capacity']} | host queue drops {t['capture_queue_drops']}\n"
                f"Archive processed {t['archive_processed']}/{t['archive_submitted']} | queue {t['archive_queue_depth']}/{t['archive_queue_capacity']} | events started {t['events_started']}\n"
                f"Evidence PNG {mb(t['evidence_png_bytes'])} / {mb(t['session_png_bytes_limit'])} | free disk {mb(r['disk_free_bytes'])} | process RSS {mb(r.get('process_rss_bytes'))}\n"
                f"Host age at preview generation {r['host_age_ms']:.1f} ms | media position {r['media_position_ms']} ms | {r['timing_status']}"
                if fps is not None else "Host rate not available")
            sky=r.get("sky")
            if sky is not None:
                self.sky_button.configure(state="normal")
                self.sky_packet=(r["index"],sky)
                if updated:self.refresh_sky_list()
                self.telemetry.set(self.telemetry.get()+f"\nSky: {sky['status']} | {sky['time_basis']} | visible {sky.get('visible_count','—')} | prediction UTC {sky.get('prediction_utc','—')}")
            else:
                self.sky_packet=None;self.sky_button.configure(state="disabled")
                if updated:self.refresh_sky_list()
            stale=self.last_received is not None and monotonic()-self.last_received>2
            self.warning.set(("STALE PREVIEW — no update for >2 s. " if stale and code is None else "")+
                "Asynchronous host counters; not sensor loss, exposure latency or confirmed meteor identity.")
        except (OSError,ValueError,TypeError,KeyError,ImportError,ArithmeticError,tk.TclError) as e:
            self.warning.set("Preview unavailable or incomplete: "+str(e)[:200])
        if code is None:self.timer=self.after(250,self.poll);return
        self.stop_button.configure(state="disabled")
        try:
            s=_json(self.session/"summary.json")
            self.phase.set(f"Ended: {s['termination']} | exit {code} | {s['processed_frames']} processed")
            a=s["archive"];c=s["capture"];v=s.get("dashboard_preview") or {}
            self.telemetry.set(self.telemetry.get()+f"\nFinal: archived processed {a['written_frames']}; evidence PNG {a['png_bytes']} bytes; host capture drops {c['queue_drops']}; preview replaced {v.get('replaced')}; preview errors {v.get('errors')}")
        except (OSError,ValueError,KeyError,TypeError):
            self.phase.set(f"Process exited {code}; no readable summary (incomplete)")
        self.warning.set("Observation ended. Final image is diagnostic only; use session verification for evidence consistency.")
