import { readFile } from 'node:fs/promises';
import { resolve, sep } from 'node:path';
import { pathToFileURL } from 'node:url';
import { createInterface } from 'node:readline';

const directory = resolve(process.argv[2]);
const local = name => pathToFileURL(resolve(directory, name)).href;
const json = async name => JSON.parse(await readFile(resolve(directory, name), 'utf8'));

const { Tokenizer } = await import(local('tokenizers.mjs'));
const ort = await import(local('ort.wasm.min.mjs'));
const tokenizer = new Tokenizer(await json('tokenizer.json'), await json('tokenizer_config.json'));
ort.env.wasm.numThreads = 1;
ort.env.wasm.wasmPaths = pathToFileURL(directory + sep).href;
const model = await readFile(resolve(directory, 'model.onnx'));
const session = await ort.InferenceSession.create(new Uint8Array(model), { executionProviders: ['wasm'] });

async function embed(text) {
  const encoded = tokenizer.encode(text);
  const ids = encoded.ids.slice(0, 256);
  if (encoded.ids.length > ids.length) ids[ids.length - 1] = encoded.ids.at(-1);
  const shape = [1, ids.length];
  const mask = new BigInt64Array(ids.length).fill(1n);
  const tensors = {
    input_ids: new ort.Tensor('int64', BigInt64Array.from(ids, BigInt), shape),
    attention_mask: new ort.Tensor('int64', mask, shape),
    token_type_ids: new ort.Tensor('int64', new BigInt64Array(ids.length), shape),
  };
  const input = Object.fromEntries(session.inputNames.map(name => [name, tensors[name]]));
  let output;
  try {
    output = await session.run(input);
    const embedding = output.last_hidden_state;
    const [batch, tokens, dimensions] = embedding.dims;
    if (batch !== 1 || tokens !== ids.length || dimensions !== 384) throw new Error('Unexpected embedding shape.');
    // This model returns one embedding per token. Each input sequence is unpadded.
    const pooled = new Array(dimensions).fill(0);
    for (let token = 0; token < tokens; token++) {
      for (let i = 0; i < dimensions; i++) pooled[i] += embedding.data[token * dimensions + i] / tokens;
    }
    return pooled;
  } finally {
    Object.values(tensors).forEach(tensor => tensor.dispose());
    if (output) Object.values(output).forEach(tensor => tensor.dispose());
  }
}

for await (const line of createInterface({ input: process.stdin })) {
  try {
    const vectors = [];
    for (const text of JSON.parse(line)) vectors.push(await embed(text));
    process.stdout.write(JSON.stringify({ vectors }) + '\n');
  } catch (error) {
    process.stdout.write(JSON.stringify({ error: error.message }) + '\n');
  }
}
await session.release();
