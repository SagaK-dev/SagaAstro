"""Preliminary desktop setup; no camera or network access."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from copy import deepcopy

from .config import FIELDS, defaults, validate, readiness
from .store import Store, ConflictError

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
        self.heading = ttk.Label(self)
        self.heading.pack(anchor="w", padx=12, pady=10)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=12)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=12, pady=12)
        for label, action in [("Back", lambda: self.move(-1)), ("Next", lambda: self.move(1)),
                              ("Save", self.save), ("Cancel", self.destroy)]:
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
        self.finished()
        self.destroy()

def run(db_path):
    root = tk.Tk()
    root.title("SagaAstro — configuration foundation")
    root.geometry("650x400")
    try:
        store = Store(db_path)
    except Exception as error:
        messagebox.showerror("Cannot open local database", str(error), parent=root)
        root.destroy()
        return
    ttk.Label(root, text="Observation profiles — acquisition NOT_IMPLEMENTED").pack(pady=12)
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
    controls = ttk.Frame(root)
    controls.pack(pady=12)
    for label, action in [("New", lambda: Editor(root, store, None, refresh)), ("Edit", edit),
                          ("Duplicate", duplicate), ("Rename", rename), ("Archive", archive)]:
        ttk.Button(controls, text=label, command=action).pack(side="left", padx=3)
    refresh()
    if not profiles:
        Editor(root, store, None, refresh)
    root.mainloop()
