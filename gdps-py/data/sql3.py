import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import sqlite3
import os

class SQLiteEditor(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SQLite Viewer & Editor")
        self.geometry("950x620")
        self.minsize(750, 480)

        self.conn = None
        self.current_table = None
        self.columns = []
        self.edit_entry = None

        self._build_ui()

    def _build_ui(self):
        # Top bar
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")

        ttk.Button(top, text="Open Database", command=self.open_db).pack(side="left")
        self.path_label = ttk.Label(top, text="No database loaded", foreground="#666")
        self.path_label.pack(side="left", padx=12)

        # Action buttons on the right side of the top bar
        self.btn_delete = ttk.Button(top, text="Delete Row", command=self.delete_row, state="disabled")
        self.btn_delete.pack(side="right", padx=(4, 0))

        self.btn_add = ttk.Button(top, text="Add Row", command=self.add_row, state="disabled")
        self.btn_add.pack(side="right", padx=4)

        self.btn_refresh = ttk.Button(top, text="Refresh", command=self.refresh_table, state="disabled")
        self.btn_refresh.pack(side="right", padx=4)

        # Main area
        main = ttk.PanedWindow(self, orient="horizontal")
        main.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # Left: table list
        left = ttk.Frame(main, width=200)
        main.add(left, weight=1)

        ttk.Label(left, text="Tables", font=("", 10, "bold")).pack(anchor="w", pady=(0, 4))
        self.table_list = tk.Listbox(left, exportselection=False, font=("Consolas", 10))
        self.table_list.pack(fill="both", expand=True)
        self.table_list.bind("<<ListboxSelect>>", self.on_table_select)

        # Right: data view
        right = ttk.Frame(main)
        main.add(right, weight=4)

        self.info_label = ttk.Label(right, text="Select a table (double-click any cell to edit)", foreground="#666")
        self.info_label.pack(anchor="w", pady=(0, 4))

        # Treeview + scrollbars
        tree_frame = ttk.Frame(right)
        tree_frame.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(tree_frame, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        # Bind double-click for cell editing
        self.tree.bind("<Double-1>", self.on_cell_double_click)

    def open_db(self):
        path = filedialog.askopenfilename(
            title="Select SQLite database",
            filetypes=[("SQLite files", "*.sqlite *.sqlite3 *.db"), ("All files", "*.*")]
        )
        if not path:
            return

        try:
            if self.conn:
                self.conn.close()
            self.conn = sqlite3.connect(path)
            self.path_label.config(text=os.path.basename(path))
            self.load_tables()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open database:\n{e}")

    def load_tables(self):
        self.table_list.delete(0, tk.END)
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = ()
        self.info_label.config(text="Select a table")
        self._set_buttons_state("disabled")

        cur = self.conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row[0] for row in cur.fetchall()]

        for t in tables:
            self.table_list.insert(tk.END, t)

        if tables:
            self.table_list.selection_set(0)
            self.on_table_select(None)

    def _set_buttons_state(self, state):
        self.btn_refresh.config(state=state)
        self.btn_add.config(state=state)
        self.btn_delete.config(state=state)

    def on_table_select(self, event):
        sel = self.table_list.curselection()
        if not sel or not self.conn:
            return

        table = self.table_list.get(sel[0])
        self.current_table = table
        self._set_buttons_state("normal")
        self.load_table_data(table)

    def refresh_table(self):
        if self.current_table:
            self.load_table_data(self.current_table)

    def load_table_data(self, table):
        self._destroy_edit_entry()
        self.tree.delete(*self.tree.get_children())

        cur = self.conn.cursor()
        try:
            cur.execute(f'PRAGMA table_info("{table}")')
            self.columns = [row[1] for row in cur.fetchall()]

            # Fetch internal rowid alongside columns to uniquely target rows during updates
            cur.execute(f'SELECT rowid, * FROM "{table}" LIMIT 500')
            rows = cur.fetchall()
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return

        self.tree["columns"] = self.columns
        for col in self.columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=120, minwidth=60)

        for row in rows:
            rowid = row[0]
            data = row[1:]
            values = ["" if v is None else str(v) for v in data]
            # Store the SQLite rowid as the Treeview item iid
            self.tree.insert("", tk.END, iid=str(rowid), values=values)

        count = len(rows)
        extra = " (showing first 500)" if count == 500 else ""
        self.info_label.config(text=f"{table}  •  {count} rows{extra}  •  Double-click any cell to edit")

    def _destroy_edit_entry(self):
        if self.edit_entry:
            self.edit_entry.destroy()
            self.edit_entry = None

    def on_cell_double_click(self, event):
        self._destroy_edit_entry()

        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return

        row_iid = self.tree.identify_row(event.y)
        col_id = self.tree.identify_column(event.x)
        if not row_iid or not col_id:
            return

        col_idx = int(col_id.replace("#", "")) - 1
        col_name = self.columns[col_idx]

        # Get cell bounding box
        bbox = self.tree.bbox(row_iid, col_id)
        if not bbox:
            return
        x, y, width, height = bbox

        current_val = self.tree.item(row_iid, "values")[col_idx]

        # Spawn Entry widget right over the clicked cell
        self.edit_entry = ttk.Entry(self.tree)
        self.edit_entry.place(x=x, y=y, width=width, height=height)
        self.edit_entry.insert(0, current_val)
        self.edit_entry.select_range(0, tk.END)
        self.edit_entry.focus_set()

        def save_edit(event=None):
            if not self.edit_entry:
                return
            new_val = self.edit_entry.get()
            self._destroy_edit_entry()

            if new_val == current_val:
                return

            # Convert empty input back to NULL if desired, or keep as string
            db_val = None if new_val == "" else new_val

            try:
                cur = self.conn.cursor()
                cur.execute(
                    f'UPDATE "{self.current_table}" SET "{col_name}" = ? WHERE rowid = ?',
                    (db_val, int(row_iid))
                )
                self.conn.commit()

                # Update UI row
                vals = list(self.tree.item(row_iid, "values"))
                vals[col_idx] = new_val
                self.tree.item(row_iid, values=vals)
            except Exception as e:
                messagebox.showerror("Update Error", f"Failed to update cell:\n{e}")

        self.edit_entry.bind("<Return>", save_edit)
        self.edit_entry.bind("<Escape>", lambda e: self._destroy_edit_entry())
        self.edit_entry.bind("<FocusOut>", lambda e: self._destroy_edit_entry())

    def add_row(self):
        if not self.conn or not self.current_table:
            return

        cur = self.conn.cursor()
        cur.execute(f'PRAGMA table_info("{self.current_table}")')
        # col info: (cid, name, type, notnull, dflt_value, pk)
        cols_info = cur.fetchall()

        # Filter out auto-incrementing primary key 'id' so SQLite assigns it
        editable_cols = [
            c for c in cols_info 
            if not (c[5] == 1 and "INT" in c[2].upper())
        ]

        dialog = tk.Toplevel(self)
        dialog.title(f"Add Row to {self.current_table}")
        dialog.geometry("420x500")
        dialog.transient(self)
        dialog.grab_set()

        canvas = tk.Canvas(dialog)
        scrollbar = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
        scroll_frame = ttk.Frame(canvas, padding=10)

        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        entries = {}
        for row_idx, col in enumerate(editable_cols):
            _, name, col_type, notnull, dflt, _ = col
            req_mark = " *" if notnull else ""
            ttk.Label(scroll_frame, text=f"{name}{req_mark} ({col_type}):").grid(
                row=row_idx, column=0, sticky="w", pady=3, padx=(0, 8)
            )
            ent = ttk.Entry(scroll_frame, width=30)
            ent.grid(row=row_idx, column=1, sticky="ew", pady=3)

            # Pre-fill sensible defaults for NOT NULL columns
            if dflt is not None:
                ent.insert(0, str(dflt).strip("'\""))
            elif notnull:
                if "INT" in col_type.upper() or "REAL" in col_type.upper():
                    ent.insert(0, "1" if name == "user_id" else "0")
                else:
                    ent.insert(0, "")

            entries[name] = (ent, notnull, col_type)

        def submit():
            col_names = []
            values = []
            for name, (ent, notnull, col_type) in entries.items():
                val = ent.get()
                if val == "" and not notnull:
                    continue
                col_names.append(f'"{name}"')
                values.append(val)

            placeholders = ", ".join(["?"] * len(values))
            cols_sql = ", ".join(col_names)
            try:
                cur.execute(
                    f'INSERT INTO "{self.current_table}" ({cols_sql}) VALUES ({placeholders})',
                    values
                )
                self.conn.commit()
                dialog.destroy()
                self.refresh_table()
            except Exception as e:
                messagebox.showerror("Insert Error", f"Failed to insert row:\n{e}", parent=dialog)

        btn_frame = ttk.Frame(scroll_frame)
        btn_frame.grid(row=len(editable_cols), column=0, columnspan=2, pady=12)
        ttk.Button(btn_frame, text="Insert Row", command=submit).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side="left", padx=5)


    def delete_row(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Delete Row", "Select a row to delete first.")
            return

        row_iid = sel[0]
        if not messagebox.askyesno("Confirm Delete", "Delete the selected row from the database?"):
            return

        try:
            cur = self.conn.cursor()
            cur.execute(f'DELETE FROM "{self.current_table}" WHERE rowid = ?', (int(row_iid),))
            self.conn.commit()
            self.tree.delete(row_iid)
        except Exception as e:
            messagebox.showerror("Delete Error", f"Failed to delete row:\n{e}")

    def on_closing(self):
        if self.conn:
            self.conn.close()
        self.destroy()

if __name__ == "__main__":
    app = SQLiteEditor()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()
