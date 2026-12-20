# What is Redstring?

This page covers the problem Redstring addresses, what it does, who it is for and why it was built. Back to the
[README](../README.md).

**The problem.** Notes, meeting minutes, reports and policy documents pile up in folders. Search finds words, not
answers, and a plain chatbot answer cannot be checked. Questions such as "what did we decide about the Acme contract,
and did Acme owe us anything later?" need facts from several files, with dates and sources taken into account.

**What it does.** `redstring index <folder>` splits the files into chunks with their line and page positions and
embeds them on your machine. `redstring ask "<question>"` asks an LLM to split the question into 1–3 searches,
retrieves passages (giving priority to those from the sources and dates the question names), sends about 2,000 tokens
of them to the LLM, and prints an answer with `[n]` citations mapped back to file and line/page.

**Who it is for.** Someone with a few hundred documents on a laptop who wants cited answers without running a server
or a vector database: a researcher, analyst or small team working over notes, reports or regulations.

**Why it was built.** It is an AI-engineering portfolio project: a working, installable package (on PyPI as
`redstring-kg`) plus the evaluation behind it, from a public benchmark to a real 2,000-document corpus collected for
stress testing. The aim is to show measured engineering decisions, including the failures, rather than a product.

How the pieces fit: [architecture.md](architecture.md).
