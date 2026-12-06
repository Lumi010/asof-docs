from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import atexit
import json
import math
from pathlib import Path
import re
import subprocess

from .model import DEFAULT_CACHE, installed
WORD = re.compile(r'[^\W_]+', re.UNICODE)
STOP = set('a an and are as at be by did do does for from had has have how i in is it of on or our the their to use was what when where which who why with will you your'.split())


@dataclass(frozen=True)
class Passage:
    path: str
    heading: str
    first: int
    last: int
    text: str

    @property
    def context(self):
        return f'{self.path}\n{self.heading}\n{self.text}'


def passages(document):
    lines = document.text.splitlines()
    start = 0
    heading = ''
    size = 0
    for i, line in enumerate(lines):
        header = re.match(r'^#{1,6}\s+(.+)', line)
        if i > start and (header or i - start >= 22 or size + len(line) > 1200):
            if any(item.strip() for item in lines[start:i]):
                yield Passage(document.path, heading, start + 1, i, '\n'.join(lines[start:i]))
            start, size = i, 0
        if header:
            heading = header.group(1)
        size += len(line) + 1
    if any(item.strip() for item in lines[start:]):
        yield Passage(document.path, heading, start + 1, len(lines), '\n'.join(lines[start:]))


def terms(text):
    return [word for word in WORD.findall(text.lower()) if word not in STOP]


class KeywordIndex:
    def __init__(self, chunks):
        self.chunks = chunks
        self.counts = [Counter(terms(chunk.context)) for chunk in chunks]
        self.lengths = [sum(count.values()) for count in self.counts]
        self.average = max(1, sum(self.lengths) / max(1, len(chunks)))
        self.frequency = Counter(word for document in self.counts for word in document)

    def rank(self, query):
        vocab = set(terms(query))
        k, b = 1.2, .75
        scored = []
        weights = {
            word: math.log1p((len(self.chunks) - self.frequency[word] + .5) / (self.frequency[word] + .5))
            for word in vocab if self.frequency[word]
        }
        for i, (count, length) in enumerate(zip(self.counts, self.lengths)):
            norm = k * (1 - b + b * length / self.average)
            score = sum(weights[word] * (k + 1) * count[word] / (norm + count[word]) for word in weights if count[word])
            if score:
                scored.append((i, score))
        return [i for i, _ in sorted(scored, key=lambda item: (-item[1], item[0]))]


class LocalEmbeddings:
    def __init__(self, cache_dir=None):
        directory = Path(cache_dir or DEFAULT_CACHE).resolve()
        if not installed(directory):
            raise RuntimeError('Run python -m asof_docs model before using semantic search.')
        try:
            self.worker = subprocess.Popen(
                ['node', str(Path(__file__).with_name('embed.mjs')), str(directory)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8',
            )
        except FileNotFoundError as error:
            raise RuntimeError('Node.js 22 or newer is required for semantic search.') from error
        atexit.register(self.close)

    def close(self):
        try:
            self.worker.stdin.close()
            self.worker.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.worker.kill()
            self.worker.wait()
        finally:
            self.worker.stdout.close()

    def encode(self, texts):
        try:
            self.worker.stdin.write(json.dumps(texts) + '\n')
            self.worker.stdin.flush()
            response = self.worker.stdout.readline()
        except OSError as error:
            raise RuntimeError('The local embedding worker stopped.') from error
        if not response:
            raise RuntimeError('The local embedding worker stopped.')
        result = json.loads(response)
        if 'error' in result:
            raise RuntimeError(result['error'])
        return tuple(normalize(value) for value in result['vectors'])

    @lru_cache(maxsize=5)
    def encode_chunks(self, chunks):
        return self.encode([chunk.context[:1800] for chunk in chunks])

    def rank(self, chunks, query):
        if not chunks:
            return []
        vector = self.encode([query])[0]
        scores = [sum(x * y for x, y in zip(vector, candidate)) for candidate in self.encode_chunks(chunks)]
        return sorted(range(len(chunks)), key=lambda i: (-scores[i], i))


def normalize(vector):
    values = tuple(float(value) for value in vector)
    length = math.sqrt(sum(value * value for value in values)) or 1
    return tuple(value / length for value in values)


def fuse(rankings):
    scores = Counter()
    for ranking in rankings:
        for position, index in enumerate(ranking, 1):
            scores[index] += 1 / (60 + position)
    return sorted(scores, key=lambda index: (-scores[index], index))
