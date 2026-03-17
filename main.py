"""
GenBank Downloader - Tkinter GUI for batch downloading GenBank sequences via Entrez.

Builds queries in the form:
    <individual_query>[Organism] AND (<global_query>) AND <SLEN>
Then downloads matching FASTA records, either combined or per-query.
"""

import os
import time
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from Bio import Entrez, SeqIO
from io import StringIO


class QueryRow(tk.Frame):
    """A single removable row for an individual query string."""

    def __init__(self, parent, on_remove):
        super().__init__(parent)
        self.entry = ttk.Entry(self, width=50)
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        self.remove_btn = ttk.Button(self, text="X", width=3, command=lambda: on_remove(self))
        self.remove_btn.pack(side=tk.RIGHT)

    def get(self):
        return self.entry.get().strip()


class GenBankDownloader(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GenBank Downloader")
        self.minsize(600, 520)
        self.query_rows: list[QueryRow] = []
        self._running = False

        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────

    def _build_ui(self):
        pad = dict(padx=8, pady=3)

        # Email
        f = ttk.LabelFrame(self, text="Entrez Email")
        f.pack(fill=tk.X, **pad)
        self.email_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.email_var, width=40).pack(fill=tk.X, padx=4, pady=4)

        # Global query
        f = ttk.LabelFrame(self, text="Global Query (applied to every search)")
        f.pack(fill=tk.X, **pad)
        self.global_var = tk.StringVar(
            value="(large subunit ribosomal RNA OR LSU OR 28S OR 26S OR 25S) AND 1:5000[SLEN]"
        )
        ttk.Entry(f, textvariable=self.global_var, width=70).pack(fill=tk.X, padx=4, pady=4)

        # Individual queries
        f = ttk.LabelFrame(self, text="Individual Queries (e.g. organism names)")
        f.pack(fill=tk.BOTH, expand=True, **pad)

        self.query_frame = tk.Frame(f)
        self.query_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        btn_frame = tk.Frame(f)
        btn_frame.pack(fill=tk.X, padx=4, pady=(0, 4))
        ttk.Button(btn_frame, text="+ Add Query", command=self._add_query_row).pack(side=tk.LEFT)

        # Add one default row
        self._add_query_row()

        # Options
        f = ttk.LabelFrame(self, text="Options")
        f.pack(fill=tk.X, **pad)

        row1 = tk.Frame(f)
        row1.pack(fill=tk.X, padx=4, pady=2)
        ttk.Label(row1, text="Output directory:").pack(side=tk.LEFT)
        self.dir_var = tk.StringVar(value=os.path.expanduser("~"))
        ttk.Entry(row1, textvariable=self.dir_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        ttk.Button(row1, text="Browse…", command=self._browse_dir).pack(side=tk.LEFT)

        row2 = tk.Frame(f)
        row2.pack(fill=tk.X, padx=4, pady=2)
        ttk.Label(row2, text="Wait between queries (s):").pack(side=tk.LEFT)
        self.wait_var = tk.StringVar(value="10")
        ttk.Entry(row2, textvariable=self.wait_var, width=6).pack(side=tk.LEFT, padx=4)

        self.combined_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="Combine all results into one FASTA", variable=self.combined_var).pack(
            side=tk.LEFT, padx=12
        )

        # Run / Stop
        btn_bar = tk.Frame(self)
        btn_bar.pack(fill=tk.X, **pad)
        self.run_btn = ttk.Button(btn_bar, text="Run", command=self._start)
        self.run_btn.pack(side=tk.LEFT, padx=4)
        self.stop_btn = ttk.Button(btn_bar, text="Stop", command=self._stop, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=4)

        # Log
        self.log = scrolledtext.ScrolledText(self, height=8, state=tk.DISABLED, wrap=tk.WORD)
        self.log.pack(fill=tk.BOTH, expand=True, **pad)

    # ── Query row management ──────────────────────────────────────────

    def _add_query_row(self):
        row = QueryRow(self.query_frame, self._remove_query_row)
        row.pack(fill=tk.X, pady=1)
        self.query_rows.append(row)

    def _remove_query_row(self, row: QueryRow):
        if len(self.query_rows) <= 1:
            return  # keep at least one
        self.query_rows.remove(row)
        row.destroy()

    # ── Helpers ───────────────────────────────────────────────────────

    def _browse_dir(self):
        d = filedialog.askdirectory()
        if d:
            self.dir_var.set(d)

    def _log(self, msg: str):
        self.log.configure(state=tk.NORMAL)
        self.log.insert(tk.END, msg + "\n")
        self.log.see(tk.END)
        self.log.configure(state=tk.DISABLED)

    def _set_running(self, state: bool):
        self._running = state
        self.run_btn.configure(state=tk.DISABLED if state else tk.NORMAL)
        self.stop_btn.configure(state=tk.NORMAL if state else tk.DISABLED)

    # ── Download logic ────────────────────────────────────────────────

    def _start(self):
        email = self.email_var.get().strip()
        if not email:
            messagebox.showerror("Error", "Please enter an email address.")
            return

        global_q = self.global_var.get().strip()
        queries = [r.get() for r in self.query_rows if r.get()]
        if not queries:
            messagebox.showerror("Error", "Add at least one individual query.")
            return

        out_dir = self.dir_var.get().strip()
        if not os.path.isdir(out_dir):
            messagebox.showerror("Error", "Output directory does not exist.")
            return

        try:
            wait = float(self.wait_var.get())
        except ValueError:
            messagebox.showerror("Error", "Wait time must be a number.")
            return

        combine = self.combined_var.get()
        self._set_running(True)
        threading.Thread(
            target=self._run_downloads,
            args=(email, global_q, queries, out_dir, wait, combine),
            daemon=True,
        ).start()

    def _stop(self):
        self._running = False

    def _run_downloads(self, email, global_q, queries, out_dir, wait, combine):
        Entrez.email = email
        combined_records = []

        for i, q in enumerate(queries):
            if not self._running:
                self._log("Stopped by user.")
                break

            full_query = f"{q}[Organism]"
            if global_q:
                full_query += f" AND {global_q}"

            self._log(f"[{i+1}/{len(queries)}] Searching: {full_query}")

            try:
                handle = Entrez.esearch(db="nucleotide", term=full_query, usehistory="y")
                search = Entrez.read(handle)
                handle.close()
                count = int(search["Count"])
                self._log(f"  Found {count} record(s).")

                if count == 0:
                    continue

                webenv = search["WebEnv"]
                query_key = search["QueryKey"]

                # Fetch in batches of 500
                batch_size = 500
                records_text = []
                for start in range(0, count, batch_size):
                    if not self._running:
                        break
                    self._log(f"  Fetching {start+1}–{min(start+batch_size, count)} of {count}…")
                    fetch_handle = Entrez.efetch(
                        db="nucleotide",
                        rettype="fasta",
                        retmode="text",
                        retstart=start,
                        retmax=batch_size,
                        webenv=webenv,
                        query_key=query_key,
                    )
                    data = fetch_handle.read()
                    fetch_handle.close()
                    records_text.append(data)

                    if start + batch_size < count:
                        time.sleep(1)  # small pause between batches

                fasta_block = "".join(records_text)

                if combine:
                    combined_records.append(fasta_block)
                else:
                    safe_name = "".join(c if c.isalnum() or c in " _-" else "_" for c in q).strip()
                    path = os.path.join(out_dir, f"{safe_name}.fasta")
                    with open(path, "w") as fh:
                        fh.write(fasta_block)
                    self._log(f"  Saved → {path}")

            except Exception as e:
                self._log(f"  ERROR: {e}")

            # Wait between queries (unless last)
            if self._running and i < len(queries) - 1:
                self._log(f"  Waiting {wait}s…")
                deadline = time.time() + wait
                while time.time() < deadline and self._running:
                    time.sleep(0.5)

        # Write combined file
        if combine and combined_records and self._running:
            path = os.path.join(out_dir, "combined_results.fasta")
            with open(path, "w") as fh:
                fh.write("".join(combined_records))
            self._log(f"Saved combined → {path}")

        self._log("Done." if self._running else "Stopped.")
        self._set_running(False)


if __name__ == "__main__":
    app = GenBankDownloader()
    app.mainloop()
