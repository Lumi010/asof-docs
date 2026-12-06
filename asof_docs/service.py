from dataclasses import asdict
from functools import lru_cache
from threading import Lock

from .repository import RepoError
from .retrieval import KeywordIndex, LocalEmbeddings, fuse, passages


class EvidenceSearch:
    def __init__(self, repo, methods=('keyword',), cache_dir=None):
        self.repo = repo
        self.methods = methods
        self.cache_dir = cache_dir
        self.semantic = None
        self.semantic_lock = Lock()

    @lru_cache(maxsize=8)
    def index(self, sha):
        chunks = tuple(chunk for doc in self.repo.documents(sha) for chunk in passages(doc))
        return KeywordIndex(chunks)

    def search(self, query, snapshot, method='keyword', limit=5):
        query = query.strip()
        if not query or len(query) > 1000:
            raise RepoError('Enter a question between 1 and 1,000 characters.')
        if method not in self.methods:
            raise RepoError('That retrieval method is disabled for this server.')
        if not 1 <= limit <= 20:
            raise RepoError('Choose between 1 and 20 passages.')
        index = self.index(snapshot.sha)
        keyword = index.rank(query)
        ranking = keyword
        if method != 'keyword' and index.chunks:
            with self.semantic_lock:
                if self.semantic is None:
                    self.semantic = LocalEmbeddings(self.cache_dir)
                semantic = self.semantic.rank(index.chunks, query)
            ranking = semantic if method == 'semantic' else fuse([keyword[:50], semantic[:50]])
        results = []
        for i in ranking[:limit]:
            evidence = index.chunks[i]
            result = asdict(evidence)
            result['url'] = self.repo.source_url(snapshot, evidence.path, evidence.first, evidence.last)
            results.append(result)
        return {'snapshot': asdict(snapshot), 'method': method, 'results': results}

    def source(self, snapshot, path):
        for doc in self.repo.documents(snapshot.sha):
            if doc.path == path:
                return {'snapshot': asdict(snapshot), 'path': path, 'lines': doc.text.splitlines()}
        raise RepoError('This document is unavailable in the selected snapshot and scope.')
