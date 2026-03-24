# GenBank Downloader

A Tkinter GUI tool for batch downloading GenBank sequences via NCBI Entrez.

## What it does

Builds Entrez queries in the form:

```
<organism>[Organism] AND (<global_query>) AND <SLEN>
```

Then downloads matching FASTA records, either as separate files per query or combined into a single file.

## Features

- Add multiple organism/query rows for batch processing
- Configurable global query (defaults to LSU/28S ribosomal RNA, 1–5000 bp)
- Fetches results in batches of 500 with Entrez history
- Option to combine all results into one FASTA or save per-query
- Adjustable wait time between queries to respect NCBI rate limits
- Threaded downloads with stop button

## Requirements

- Python 3.10+
- Biopython

```bash
pip install biopython
```

## Usage

```bash
python main.py
```

1. Enter your email (required by NCBI Entrez)
2. Edit the global query if needed
3. Add organism names as individual queries
4. Choose an output directory
5. Click **Run**
