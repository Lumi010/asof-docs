# As-of Docs

Find what a project’s documentation said at a release or on a particular day. Give As-of Docs a local Git repository, ask a question, and open the matched lines in the commit that supplied them. Compare two versions to check when a retry rule, deadline, or runbook changed.

![The same question about a download link shown against two Git releases](docs/demo.png)

## Try it

Requires Python 3.10+ and Git. The keyword search uses the Python standard library.

```sh
python -m asof_docs serve --demo
```

Open [127.0.0.1:8796](http://127.0.0.1:8796/). The demo starts with a fictional service whose download links expired after 48 hours in `v1` and 12 hours in `v3`. Click **Open source** to see the matching lines in either revision.

To search an existing repository, point to its local checkout. Use `--prefix` if you want to focus on one directory.

```sh
python -m asof_docs serve path/to/checkout --prefix docs
python -m asof_docs query path/to/checkout "Who handles fulfillment outages?" --ref main --as-of 2025-05-01
```

The as-of date is a UTC calendar date, inclusive through the end of the day. As-of search walks the selected ref’s first-parent history so a change made on a branch becomes visible when that branch enters the selected history. Search uses committed `.md`, `.mdx`, `.txt`, `.rst`, and `.adoc` files. GitHub remotes get links pinned to the full commit hash and line range. A shallow clone can only answer from the history it has.

## Semantic and hybrid search

With Node.js 22+ available on `PATH`, download the model and its runtime once. The installer verifies the SHA-256 of each asset. Later searches use the local cache and run inference on the CPU. The server reads your repository on loopback.

```sh
python -m asof_docs model
python -m asof_docs serve --demo --semantic
python -m asof_docs query path/to/checkout "Where did we record the recovery procedure?" --method hybrid
```

Keyword search ranks by BM25. Semantic search embeds the question and passages with quantized MiniLM and ranks them by cosine similarity. Hybrid search combines both ranked lists with reciprocal rank fusion. All three methods resolve the Git revision before ranking. The interface displays source passages verbatim so the version and wording can be checked directly.

## Evaluation

The included pilot uses 12 hand-labelled questions covering 20 revision-specific evidence targets in three fictional releases. A target counts as found when one of the top three passages contains the expected evidence in the expected file and commit. A question counts as covered when all its targets are found.

| Retrieval | Evidence found @3 | Questions covered @3 | Future snapshots used |
| --- | ---: | ---: | ---: |
| Latest commit only, keyword | 7/20 | 1/12 | 13 |
| Correct snapshot, keyword | 17/20 | 9/12 | 0 |
| Correct snapshot, semantic | 20/20 | 12/12 | 0 |
| Correct snapshot, hybrid | 20/20 | 12/12 | 0 |

The latest-only baseline always uses the final release, so it can’t pass a target that requires an older commit. Fixing the snapshot accounts for most of the improvement here. The remaining keyword misses involved wording such as “cold storage” versus “archived bulk exports.” The fixture is small and manually constructed. It checks version handling and retrieval behavior on these examples.

```sh
python -m unittest discover -s tests -v
python -m research.evaluate             # keyword comparison
python -m research.evaluate --semantic  # all four methods, after model setup
```

[Benchmark questions](research/questions.json) · [Saved results and misses](research/results.json)

## Code map

| File | What it does |
| --- | --- |
| [`repository.py`](asof_docs/repository.py) | Resolves the requested Git snapshot and reads its documentation blobs without checking out another revision. |
| [`retrieval.py`](asof_docs/retrieval.py) | Splits documents into line-addressable passages and ranks them. |
| [`embed.mjs`](asof_docs/embed.mjs) | Runs local MiniLM inference, pools token embeddings, and returns vectors to Python. |
| [`service.py`](asof_docs/service.py) | Builds the evidence response with a commit, path, and line range. |
| [`server.py`](asof_docs/server.py) | Serves the local browser interface and read-only evidence endpoints. |

The first release is sized for a project’s documentation folder. A snapshot can contain up to 400 supported documents or 8 MB of text, with a 256 KB per-file limit. The English embedding model can rank something plausible even when the requested fact is missing, so check the cited passage.

## References

- [TEMPO, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.291/) covers evidence retrieval across time. It informed the multi-revision questions in the bundled pilot.
- [MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [ONNX Runtime Web](https://onnxruntime.ai/docs/tutorials/web/), and [Hugging Face Tokenizers.js](https://github.com/huggingface/tokenizers.js) are used by semantic search.
