# Indexing at scale

This page covers how indexing behaves on large folders: time, memory, bad files and interrupted runs. Back to the
[README](../README.md).

The largest index built ("Stage B", see [real_corpus.md](real_corpus.md)): 487 real documents / 68,906 chunks /
5.5 M words in about 98 minutes on one 16 GB Windows laptop, CPU only (embedding 5,419 of 5,890 s, about 92%), peak
memory about 2.3 GB, index about 273 MB (database file). Built with 0.2.0 and the embedding batch size set to 32,
which is the 0.2.1 default. `--embed-batch-size` / `index(embed_batch_size=)` change it; larger values need much more
RAM on long chunks.

- **A bad file doesn't stop the run.** A file that cannot be read or embedded is listed as `skipped` with the
  reason, the others are indexed; a file that was indexed before keeps its previous version
  (`re-read failed, kept previous version: …`).
- **No resume within a group; interrupt = rerun.** Chunks are embedded and committed in groups of up to 2,048; an
  interrupted run keeps the committed groups, and running `index` again re-checks every file and embeds the rest.
- Every run re-reads every file (to compare fingerprints), and holds the text of all new chunks in memory before
  embedding (about 20 MB per 1,000 chunks).
- Embedding on a CPU is the main cost: about 11–14 chunks a second on the test laptop.
