"""Install checksum-pinned semantic search files in the local cache."""

from hashlib import sha256
from pathlib import Path
from shutil import which
import subprocess
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen


DEFAULT_CACHE = Path('.cache/model')
HF = 'https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41'
ORT = 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist'
FILES = {
    'model.onnx': (f'{HF}/onnx/model_quint8_avx2.onnx', 'b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21'),
    'tokenizer.json': (f'{HF}/tokenizer.json', 'be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037'),
    'tokenizer_config.json': (f'{HF}/tokenizer_config.json', 'acb92769e8195aabd29b7b2137a9e6d6e25c476a4f15aa4355c233426c61576b'),
    'tokenizers.mjs': ('https://cdn.jsdelivr.net/npm/@huggingface/tokenizers@0.2.0/dist/tokenizers.mjs', '1c4a848f86156201c033d6cd08c4cf81ae1088552acec3367f31ef086edf5af0'),
    'ort.wasm.min.mjs': (f'{ORT}/ort.wasm.min.mjs', 'c21d9c326d453a4a61398270c804d5979e118540597cb0c07f7b3d64e6098234'),
    'ort-wasm-simd-threaded.mjs': (f'{ORT}/ort-wasm-simd-threaded.mjs', '30ed0b5cd1182ede931fea448afb567d4dc705ec957af09f108a2be5f770dac3'),
    'ort-wasm-simd-threaded.wasm': (f'{ORT}/ort-wasm-simd-threaded.wasm', '4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d'),
}


def installed(directory):
    for name, (_, digest) in FILES.items():
        path = directory / name
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
            return False
    return True


def install(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in FILES.items():
        path = directory / name
        if path.is_file() and sha256(path.read_bytes()).hexdigest() == digest:
            continue
        print(f'Downloading {name}…', flush=True)
        temporary = None
        try:
            with NamedTemporaryFile(dir=directory, suffix='.download', delete=False) as file:
                temporary = Path(file.name)
            curl = which('curl')
            if curl:
                try:
                    subprocess.run([curl, '--fail', '--silent', '--show-error', '--location',
                                    '--proto', '=https', '--proto-redir', '=https', '--max-filesize', '30000000',
                                    '--connect-timeout', '10', '--max-time', '90', '--retry', '2',
                                    '--output', str(temporary), url], check=True, timeout=285)
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                    raise RuntimeError(f'Could not download {name}. Try the model command again.') from error
                data = temporary.read_bytes()
            else:
                with urlopen(Request(url, headers={'User-Agent': 'As-of-Docs/1.0'}), timeout=45) as response:
                    data = response.read(30_000_001)
                temporary.write_bytes(data)
            if sha256(data).hexdigest() != digest:
                raise RuntimeError(f'Checksum mismatch for {name}.')
            temporary.replace(path)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
