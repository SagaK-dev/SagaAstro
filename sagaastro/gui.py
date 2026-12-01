"""Desktop setup and explicit local observation launcher."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import sqlite3
import subprocess
from pathlib import Path
from importlib.util import find_spec
from .launcher import observation_command
from copy import deepcopy

from .config import FIELDS, defaults, validate, readiness
from .store import Store, ConflictError
from .exchange import export_profile, import_profile, backup_database
from .runtime import inventory

GROUPS = list(FIELDS)

class Editor(tk.Toplevel):
    def __init__(self, parent, store, record, finished):
        super().__init__(parent)
        self.title("SagaAstro — setup / settings")
        self.geometry("740x650")
        self.store, self.record, self.finished = store, record, finished
        self.config_data = deepcopy(record["config"] if record else defaults())
        self.step = 0
        self.inputs = {}
        self.name = tk.StringVar(value=record["name"] if record else "Default")
        ttk.Label(self, text="Profile name (new profiles only)").pack(anchor="w", padx=12)
        ttk.Entry(self, textvariable=self.name, state="readonly" if record else "normal").pack(fill="x", padx=12)
        self.profile_id = record["profile_id"] if record else None
        try:
            draft = store.load_draft(self.profile_id)
            if draft and messagebox.askyesno("Resume", "Resume saved setup draft?", parent=self):
                self.config_data = draft["config"]
                self.step = draft["step"]
                self.name.set(draft["name"])
            elif draft and messagebox.askyesno("Discard", "Discard saved draft?", parent=self):
                store.discard_draft(self.profile_id)
        except (ValueError, ConflictError, sqlite3.Error) as error:
            messagebox.showwarning("Draft unavailable", str(error), parent=self)
        self.heading = ttk.Label(self)
        self.heading.pack(anchor="w", padx=12, pady=10)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=12)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=12, pady=12)
        for label, action in [("Back", lambda: self.move(-1)), ("Next", lambda: self.move(1)),
                              ("Save", self.save), ("Save draft", self.save_draft),
                              ("Reset section", self.reset_section), ("Cancel", self.destroy)]:
            ttk.Button(buttons, text=label, command=action).pack(side="left", padx=4)
        self.render()

    def render(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.inputs = {}
        self.heading.config(text=f"STEP {self.step+1}/8 — " +
                            (GROUPS[self.step] if self.step < 7 else "Review"))
        if self.step == 7:
            try:
                status = readiness(self.config_data)
                text = "\n".join(f"{key}: {value}" for key, value in status.items())
            except ValueError as error:
                text = str(error)
            ttk.Label(self.body, text=text, justify="left").pack(anchor="w")
            ttk.Label(self.body, text="Unknown values may be saved. No observation is performed.").pack(anchor="w")
            return
        group = GROUPS[self.step]
        if group == "runtime":
            ttk.Button(self.body, text="Local environment inventory", command=self.show_inventory).pack(anchor="w")
        canvas = tk.Canvas(self.body, highlightthickness=0)
        scroll = ttk.Scrollbar(self.body, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        frame = ttk.Frame(canvas)
        window = canvas.create_window((0,0), window=frame, anchor="nw")
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text="Blank = unknown; boolean: true / false").grid(row=0, column=0, columnspan=2, sticky="w")
        for i, (key, spec) in enumerate(FIELDS[group].items(), 1):
            value = self.config_data[group][key]
            var = tk.StringVar(value="" if value is None else str(value).lower() if type(value) is bool else str(value))
            ttk.Label(frame, text=key).grid(row=i, column=0, sticky="w", pady=3, padx=(0,10))
            if spec[0] is bool:
                widget = ttk.Combobox(frame, textvariable=var, values=("", "true", "false"), state="readonly")
            else:
                widget = ttk.Entry(frame, textvariable=var)
            widget.grid(row=i, column=1, sticky="ew", pady=3)
            self.inputs[key] = var

    def collect(self):
        if self.step == 7:
            return
        group = GROUPS[self.step]
        candidate = deepcopy(self.config_data)
        for key, var in self.inputs.items():
            raw = var.get().strip()
            typ = FIELDS[group][key][0]
            if not raw:
                value = None
            elif typ is bool:
                if raw not in ("true", "false"):
                    raise ValueError(f"{key}: invalid boolean")
                value = raw == "true"
            else:
                value = typ(raw)
            candidate[group][key] = value
        # Full validation at save/review; cross-section fields may be edited separately.
        self.config_data = candidate

    def move(self, delta):
        try:
            self.collect()
            self.step = max(0, min(7, self.step+delta))
            self.render()
        except ValueError as error:
            messagebox.showerror("Invalid input", str(error), parent=self)

    def show_inventory(self):
        data = inventory(self.store.path.parent)
        messagebox.showinfo("Local environment (auto-detected)",
                            "\n".join(f"{k}: {v if v is not None else 'UNKNOWN'}" for k,v in data.items()),
                            parent=self)

    def reset_section(self):
        if self.step < 7 and messagebox.askyesno("Reset", "Reset this section to defaults?", parent=self):
            group = GROUPS[self.step]
            self.config_data[group] = defaults()[group]
            self.render()

    def save_draft(self):
        try:
            self.collect()
            self.store.save_draft(self.profile_id, self.name.get(), self.config_data,
                                  self.step, self.record["revision"] if self.record else None)
        except (ValueError, ConflictError, KeyError, OSError, sqlite3.Error) as error:
            messagebox.showerror("Draft not saved", str(error), parent=self)
            return
        messagebox.showinfo("Saved", "Local setup draft saved. You can close and resume.", parent=self)

    def save(self):
        try:
            self.collect()
            config = validate(self.config_data)
            if self.record:
                self.store.update(self.record["profile_id"], config, self.record["revision"])
            else:
                self.store.create(self.name.get(), config)
        except (ValueError, ConflictError, KeyError, OSError) as error:
            messagebox.showerror("Save failed", str(error), parent=self)
            return
        except Exception as error:
            messagebox.showerror("Database error", str(error), parent=self)
            return
        try:
            self.store.discard_draft(self.profile_id)
        except sqlite3.Error as error:
            messagebox.showwarning("Profile saved", f"Could not clear old draft: {error}", parent=self)
        self.finished()
        self.destroy()

def run(db_path):
    root = tk.Tk()
    root.title("SagaAstro — configuration foundation")
    root.geometry("860x620")
    try:
        store = Store(db_path)
    except Exception as error:
        messagebox.showerror("Cannot open local database", str(error), parent=root)
        root.destroy()
        return
    ttk.Label(root, text="Observation profiles — experimental observation launcher").pack(pady=12)
    box = tk.Listbox(root, exportselection=False)
    box.pack(fill="both", expand=True, padx=12)
    profiles = []
    def refresh():
        profiles[:] = store.list()
        box.delete(0, tk.END)
        for profile in profiles:
            box.insert(tk.END, f"{profile['name']} — revision {profile['current_revision']}")
    def selected():
        selection = box.curselection()
        if not selection:
            return None
        return profiles[selection[0]]["id"]
    def edit():
        profile_id = selected()
        if profile_id:
            Editor(root, store, store.get(profile_id), refresh)
    def duplicate():
        profile_id = selected()
        if profile_id:
            name = simpledialog.askstring("Duplicate", "New profile name", parent=root)
            if name is not None:
                try:
                    store.duplicate(profile_id, name)
                    refresh()
                except (ValueError, KeyError) as error:
                    messagebox.showerror("Duplicate failed", str(error), parent=root)
    def rename():
        profile_id = selected()
        if profile_id:
            name = simpledialog.askstring("Rename", "Profile name", parent=root)
            if name is not None:
                try:
                    store.rename(profile_id, name)
                    refresh()
                except (ValueError, KeyError) as error:
                    messagebox.showerror("Rename failed", str(error), parent=root)
    def archive():
        profile_id = selected()
        if profile_id and messagebox.askyesno("Archive", "Hide profile; keep historical revisions?", parent=root):
            store.archive(profile_id)
            refresh()
    def exchange_action(action):
        try:
            if action == "import":
                path = filedialog.askopenfilename(parent=root, filetypes=[("JSON", "*.json")])
                if path:
                    import_profile(store, path)
                    refresh()
                return
            profile_id = selected()
            if action == "export" and not profile_id:
                return
            if not messagebox.askyesno("Privacy", "File may contain precise site coordinates. Save locally?", parent=root):
                return
            suffix = ".json" if action == "export" else ".sqlite3"
            path = filedialog.asksaveasfilename(parent=root, defaultextension=suffix)
            if path:
                if action == "export":
                    export_profile(store, profile_id, path)
                else:
                    backup_database(store, path)
                messagebox.showinfo("Saved", "Created new local file. Existing files are never overwritten.", parent=root)
        except (OSError, ValueError, KeyError, sqlite3.Error) as error:
            messagebox.showerror("Operation failed", str(error), parent=root)

    def history():
        profile_id = selected()
        if not profile_id:
            return
        record = store.get(profile_id)
        rows = store.history(profile_id)
        text = "\n".join(f"{r['revision']}: {r['timestamp']} / {r['calibration']}" for r in rows)
        rev = simpledialog.askinteger("Revision history", text + "\n\nRestore revision (Cancel to close):",
                                      minvalue=1, maxvalue=record["revision"], parent=root)
        if rev is not None and messagebox.askyesno("Restore", "Append a new revision from this old one?", parent=root):
            try:
                store.restore_revision(profile_id, rev, record["revision"])
                refresh()
            except (ValueError, ConflictError, KeyError, sqlite3.Error) as error:
                messagebox.showerror("Restore failed", str(error), parent=root)

    child = None
    active_session=None
    state = tk.StringVar(value="Observation: idle")
    archive_policy=tk.StringVar(value="eager")
    ring_mb=tk.StringVar(value="32")
    monitor_resources=tk.BooleanVar(value=False)
    capture_queue=tk.StringVar(value="4")
    archive_queue=tk.StringVar(value="2")
    encode_workers=tk.StringVar(value="1")
    start_frame=tk.StringVar(value="0")
    end_frame=tk.StringVar(value="")
    video_preview=tk.BooleanVar(value=False)
    video_decoder=tk.StringVar(value="opencv")
    dashboard_enabled=tk.BooleanVar(value=False)
    night_preview=tk.BooleanVar(value=False)
    sky_config=tk.StringVar(value="")
    dashboard_window=None
    active_dashboard=False
    progress_value=tk.DoubleVar(value=0)
    def stop_active(expected_child=None,expected_session=None):
        if child is None or child.poll() is not None:return
        if expected_child is not None and (child is not expected_child or active_session!=expected_session):return
        from .progress import request_stop
        try:
            request_stop(active_session)
            state.set("Stop requested; finalizing after current work.")
        except (OSError,ValueError) as error:
            messagebox.showinfo("Stop",str(error)+"; retry after session creation.",parent=root)
    def poll_child():
        nonlocal child
        if child is None:
            return
        code=child.poll()
        if code is None:
            from .progress import read_progress
            try:
                p=read_progress(active_session)
                n=p["expected_frames"];count=p["processed_frames"]
                progress_value.set(min(100,100*count/n) if n else 0)
                total=f" / ~{n}" if p["expected_basis"]=="BACKEND_REPORTED_UNVERIFIED" else f" / {n}" if n is not None else ""
                state.set(f"{p['state']}: {count}{total} frames; skipped {p['skipped_source_frames']}")
            except (OSError,ValueError,KeyError,TypeError):pass
            root.after(250,poll_child)
            return
        child=None
        stop_button.configure(state="disabled")
        from .verify import _json
        try:
            summary=_json(active_session/"summary.json")
            rr=summary.get("recorded_range")
            label=rr["status"] if rr is not None else summary["termination"]
            state.set(f"{label}: {summary['processed_frames']} frames; exit {code}. Verify session.")
        except (OSError,ValueError,KeyError,TypeError):
            state.set(f"Observation process exited: {code}. No readable summary; incomplete.")
    def launch(camera):
        nonlocal child,active_session,dashboard_window,active_dashboard
        if child is not None and child.poll() is None:
            messagebox.showinfo("Running","Stop the active observation first.",parent=root)
            return
        profile_id=selected()
        if not profile_id:
            messagebox.showinfo("Profile","Select an observation profile first.",parent=root)
            return
        if not find_spec("cv2") or not find_spec("numpy"):
            messagebox.showerror("Dependencies","Install requirements-video.txt first.",parent=root)
            return
        if not camera and video_decoder.get()=="pyav" and not find_spec("av"):
            messagebox.showerror("Dependencies","Install sagaastro[pts] for PyAV decoding.",parent=root);return
        dashboard=dashboard_enabled.get()
        if dashboard and not find_spec('PIL'):
            messagebox.showerror('Dependencies','Install Pillow (requirements-photo.txt) for the dashboard.',parent=root);return
        sky_path=Path(sky_config.get()) if sky_config.get().strip() else None
        if sky_path is not None and (not dashboard or not find_spec("astropy")):
            messagebox.showerror("Sky predictions","Enable the dashboard and install requirements-astro.txt.",parent=root);return
        if night_preview.get() and not dashboard:
            messagebox.showerror('Dashboard','Red preview requires integrated dashboard.',parent=root);return
        if camera:
            source=simpledialog.askinteger("Camera","Local camera index (0–63)",minvalue=0,maxvalue=63,parent=root)
            if source is None: return
        else:
            source=filedialog.askopenfilename(parent=root,filetypes=[("Video","*.mp4 *.avi *.mov *.mkv *.webm *.m4v *.mts *.m2ts *.mpg *.mpeg *.wmv *.mxf *.3gp"),("All files","*")])
            if not source: return
        parent=filedialog.askdirectory(parent=root,title="Choose local session parent folder")
        if not parent: return
        name=simpledialog.askstring("Session","New folder name (letters, digits, hyphen, underscore)",parent=root)
        if not name: return
        import re
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",name):
            messagebox.showerror("Session","Invalid folder name.",parent=root)
            return
        if not messagebox.askyesno("Start observation",
            "Open selected local input and save candidate frames and profile data locally? "
            "The profile may contain precise coordinates. Use Stop observation or Q/Esc in preview. "
            "Most profile fields are not yet applied. "+("Dashboard retains the latest local diagnostic JPEG, including non-event frames." if dashboard else ""),parent=root):
            return
        try:
            record=store.get(profile_id)
            active_session=Path(parent)/name
            command=observation_command(source,active_session,store.path,profile_id,record["revision"],
                archive_policy=archive_policy.get(),ring_mb=int(ring_mb.get()),resource_monitor=monitor_resources.get(),
                capture_queue=int(capture_queue.get()),archive_queue=int(archive_queue.get()),encode_workers=int(encode_workers.get()),start_frame=0 if camera else int(start_frame.get()),
                end_frame=None if camera or not end_frame.get().strip() else int(end_frame.get()),
                preview=(camera or video_preview.get()) and not dashboard,progress=True,decoder="opencv" if camera else video_decoder.get(),dashboard=dashboard,night_preview=night_preview.get(),sky_config=sky_path)
            child=subprocess.Popen(command,shell=False)
            active_dashboard=dashboard
        except (OSError,ValueError,KeyError,sqlite3.Error) as error:
            messagebox.showerror("Start failed",str(error),parent=root)
            return
        if dashboard_window is not None and dashboard_window.winfo_exists():dashboard_window.close()
        dashboard_window=None
        if dashboard:
            from .dashboard_gui import DashboardWindow
            dashboard_window=DashboardWindow(root,active_session,child,lambda c=child,s=active_session:stop_active(c,s))
        progress_value.set(0)
        stop_button.configure(state="normal")
        state.set("Opening/hashing local input…")
        root.after(250,poll_child)
    def close_root():
        if child is not None and child.poll() is None:
            messagebox.showinfo("Observation active","Stop observation and wait for finalization before closing settings.",parent=root)
            return
        from .photo_gui import PhotoWindow
        from .photo_series_gui import PhotoSeriesWindow
        from .video_export_gui import VideoExportWindow
        from .catalog_gui import CatalogWindow
        from .target_search_gui import TargetSearchWindow
        from .discovery_gui import DiscoveryWindow
        if any(isinstance(w,(PhotoWindow,PhotoSeriesWindow,VideoExportWindow,CatalogWindow,TargetSearchWindow,DiscoveryWindow)) and w.pending for w in root.winfo_children()):
            messagebox.showinfo("Photo analysis active","Wait for local photo analysis to finish before closing.",parent=root);return
        root.destroy()
    root.protocol("WM_DELETE_WINDOW",close_root)

    controls = ttk.Frame(root)
    controls.pack(pady=12)
    for label, action in [("New", lambda: Editor(root, store, None, refresh)), ("Edit", edit),
                          ("Duplicate", duplicate), ("Rename", rename), ("Archive", archive)]:
        ttk.Button(controls, text=label, command=action).pack(side="left", padx=3)
    tools = ttk.Frame(root)
    tools.pack(pady=(0,12))
    for label, action in [("Import", lambda: exchange_action("import")),
                          ("Export", lambda: exchange_action("export")),
                          ("Backup", lambda: exchange_action("backup")), ("History", history)]:
        ttk.Button(tools, text=label, command=action).pack(side="left", padx=3)
    from .target_search_gui import TargetSearchWindow
    ttk.Button(root,text="Search targets in multiple photos (P0)",command=lambda:TargetSearchWindow(root)).pack(pady=6)
    from .discovery_gui import DiscoveryWindow
    ttk.Button(root,text="Discover stars / constellations / satellites (P0)",command=lambda:DiscoveryWindow(root)).pack(pady=6)
    obs = ttk.Frame(root)
    obs.pack(pady=(0,8))
    ttk.Button(obs,text="Observe camera",command=lambda:launch(True)).pack(side="left",padx=3)
    ttk.Button(obs,text="Analyze video",command=lambda:launch(False)).pack(side="left",padx=3)
    def launch_photo():
        if not all(find_spec(x) for x in ("PIL","cv2","numpy")):
            messagebox.showerror("Dependencies","Install requirements-photo.txt first.",parent=root);return
        from .photo_gui import PhotoWindow
        from .observe import profile_snapshot
        pid=selected()
        try:
            snapshot=profile_snapshot(store.path,pid,store.get(pid)["revision"]) if pid else None
            PhotoWindow(root,snapshot)
        except (OSError,ValueError,KeyError,sqlite3.Error) as error:
            messagebox.showerror("Photo",str(error),parent=root)
    ttk.Button(obs,text="Analyze photo",command=launch_photo).pack(side="left",padx=3)
    def launch_series():
        if not all(find_spec(x) for x in ("PIL","cv2","numpy")):
            messagebox.showerror("Dependencies","Install requirements-photo.txt first.",parent=root);return
        from .photo_series_gui import PhotoSeriesWindow
        PhotoSeriesWindow(root)
    ttk.Button(obs,text="Photo pair / stack",command=launch_series).pack(side="left",padx=3)
    from .history_gui import open_history
    ttk.Button(obs,text="Observation history",command=lambda:open_history(root)).pack(side="left",padx=3)
    policies=ttk.Frame(root);policies.pack(pady=4)
    ttk.Label(policies,text="Archive:").pack(side="left")
    ttk.Combobox(policies,textvariable=archive_policy,values=("eager","deferred"),state="readonly",width=10).pack(side="left",padx=4)
    ttk.Label(policies,text="Ring MiB:").pack(side="left")
    ttk.Entry(policies,textvariable=ring_mb,width=6).pack(side="left",padx=4)
    ttk.Checkbutton(policies,text="Resource samples",variable=monitor_resources).pack(side="left",padx=4)
    tuning=ttk.Frame(root);tuning.pack(pady=4)
    for label,value,maximum in (("Capture queue",capture_queue,32),("Archive queue",archive_queue,16),("PNG workers",encode_workers,4)):
        ttk.Label(tuning,text=label).pack(side="left",padx=3)
        ttk.Spinbox(tuning,from_=1,to=maximum,textvariable=value,width=4).pack(side="left",padx=3)
    ttk.Label(root,text="Deferred uses decoded RAM; bigger queues may increase latency. Eager requires one PNG worker.").pack()
    video_options=ttk.Frame(root);video_options.pack(pady=4)
    ttk.Label(video_options,text="Recorded start frame (0-based)").pack(side="left")
    ttk.Entry(video_options,textvariable=start_frame,width=8).pack(side="left",padx=4)
    ttk.Label(video_options,text="End (exclusive, blank=all)").pack(side="left")
    ttk.Entry(video_options,textvariable=end_frame,width=8).pack(side="left",padx=4)
    ttk.Checkbutton(video_options,text="Video preview",variable=video_preview).pack(side="left",padx=4)
    dashboard_options=ttk.Frame(root);dashboard_options.pack(pady=4)
    ttk.Checkbutton(dashboard_options,text="Integrated dashboard (local latest JPEG)",variable=dashboard_enabled).pack(side="left",padx=4)
    ttk.Checkbutton(dashboard_options,text="Dim red preview",variable=night_preview).pack(side="left",padx=4)
    def show_dashboard():
        nonlocal dashboard_window
        if child is None or child.poll() is not None:return
        if dashboard_window is not None and dashboard_window.winfo_exists():dashboard_window.lift();return
        if not active_dashboard:return
        from .dashboard_gui import DashboardWindow
        dashboard_window=DashboardWindow(root,active_session,child,lambda c=child,s=active_session:stop_active(c,s))
    ttk.Button(dashboard_options,text="Show dashboard",command=show_dashboard).pack(side="left",padx=4)
    sky_options=ttk.Frame(root);sky_options.pack(pady=4,fill="x",padx=12)
    ttk.Label(sky_options,text="Fixed sky config (optional)").pack(side="left",padx=3)
    ttk.Entry(sky_options,textvariable=sky_config).pack(side="left",fill="x",expand=True,padx=3)
    def choose_sky():
        path=filedialog.askopenfilename(parent=root,filetypes=[("JSON","*.json")])
        if path:sky_config.set(path)
    ttk.Button(sky_options,text="Browse",command=choose_sky).pack(side="left",padx=3)
    ttk.Button(sky_options,text="Clear",command=lambda:sky_config.set("")).pack(side="left",padx=3)
    video_tools=ttk.Frame(root);video_tools.pack(pady=4)
    ttk.Label(video_tools,text="Recorded decoder:").pack(side="left")
    ttk.Combobox(video_tools,textvariable=video_decoder,values=("opencv","pyav"),state="readonly",width=10).pack(side="left",padx=4)
    from .video_export_gui import VideoExportWindow
    ttk.Button(video_tools,text="Export annotated video",command=lambda:VideoExportWindow(root)).pack(side="left",padx=4)
    from .catalog_gui import CatalogWindow
    ttk.Button(video_tools,text="Local catalog",command=lambda:CatalogWindow(root)).pack(side="left",padx=4)
    progress_bar=ttk.Progressbar(root,variable=progress_value,maximum=100,mode="determinate")
    progress_bar.pack(fill="x",padx=12,pady=4)
    stop_button=ttk.Button(root,text="Stop observation",command=stop_active,state="disabled")
    stop_button.pack()
    ttk.Label(root,textvariable=state).pack(pady=4)
    refresh()
    if not profiles:
        Editor(root, store, None, refresh)
    root.mainloop()
