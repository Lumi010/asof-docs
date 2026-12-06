const $ = id => document.getElementById(id);

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function request(path, params = {}) {
  const response = await fetch(`${path}?${new URLSearchParams(params)}`);
  const json = await response.json();
  if (!response.ok) throw new Error(json.error);
  return json;
}

async function showSource(snapshot, evidence) {
  const dialog = $('source');
  $('source-title').textContent = `${evidence.path} · ${snapshot.sha.slice(0, 8)}`;
  $('source-lines').replaceChildren(element('li', 'Reading source…'));
  dialog.showModal();
  try {
    const source = await request('api/source', { ref: snapshot.sha, path: evidence.path });
    const lines = document.createDocumentFragment();
    source.lines.forEach((text, index) => {
      const line = element('li', text);
      if (index + 1 >= evidence.first && index + 1 <= evidence.last) line.className = 'highlight';
      lines.append(line);
    });
    $('source-lines').replaceChildren(lines);
    $('source-lines').querySelector('.highlight')?.scrollIntoView({ block: 'center' });
  } catch (error) {
    $('source-lines').replaceChildren(element('li', error.message));
  }
}

function render(result, name) {
  const section = element('section');
  const { snapshot } = result;
  section.append(element('h2', name));
  section.append(element('p', `${snapshot.sha.slice(0, 8)} · ${snapshot.date} · ${snapshot.subject}`, 'metadata'));
  if (!result.results.length) section.append(element('p', 'No matching passages in this snapshot.'));
  for (const evidence of result.results) {
    const article = element('article');
    article.append(element('h2', evidence.heading || evidence.path));
    article.append(element('p', `${evidence.path}:${evidence.first}–${evidence.last}`, 'metadata'));
    article.append(element('pre', evidence.text));
    const links = element('div', '', 'source-links');
    const source = element('button', 'Open source');
    source.type = 'button';
    source.addEventListener('click', () => showSource(snapshot, evidence));
    links.append(source);
    if (evidence.url) {
      const link = element('a', 'View on GitHub');
      link.href = evidence.url;
      links.append(link);
    }
    article.append(links);
    section.append(article);
  }
  return section;
}

$('compare').addEventListener('change', () => { $('comparison').hidden = !$('compare').checked; });
$('search').addEventListener('submit', async event => {
  event.preventDefault();
  const shared = { q: $('question').value, method: $('method').value };
  const ref = { ref: $('ref').value, date: $('date').value };
  const other = $('compare').checked ? { ref: $('other-ref').value, date: $('other-date').value } : null;
  $('results').replaceChildren();
  $('submit').disabled = true;
  $('status').textContent = 'Searching the selected snapshots…';
  try {
    const selected = await request('api/search', { ...shared, ...ref });
    $('results').append(render(selected, 'Selected revision'));
    if (other) {
      const comparison = await request('api/search', { ...shared, ...other });
      $('results').append(render(comparison, 'Compared revision'));
    }
    $('status').textContent = '';
  } catch (error) {
    $('status').textContent = error.message;
  } finally {
    $('submit').disabled = false;
  }
});

request('api/options').then(options => {
  const labels = { keyword: 'Keyword', semantic: 'Semantic', hybrid: 'Hybrid' };
  $('method').replaceChildren(...options.methods.map(value => new Option(labels[value], value)));
  if (options.scope) $('context').textContent = `Scope: ${options.scope}`;
  if (options.demo) {
    $('context').textContent = 'Sample repository · Fictional service documentation';
    $('question').value = 'How long do customer download links last?';
    $('ref').value = 'v1';
    $('other-ref').value = 'v3';
    $('compare').checked = true;
    $('comparison').hidden = false;
    $('search').requestSubmit();
  }
}).catch(error => { $('status').textContent = error.message; });
