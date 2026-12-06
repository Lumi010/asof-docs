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
  const date = new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeZone: 'UTC' });
  section.append(element('p', `Saved ${date.format(new Date(snapshot.date))}`, 'metadata'));
  const [top, ...more] = result.results;
  if (top) section.append(renderPassage(snapshot, top));
  else section.append(element('p', 'No matching text in this version.'));
  if (more.length) {
    const details = element('details', '', 'more');
    details.append(element('summary', `More matches (${more.length})`));
    details.append(...more.map(evidence => renderPassage(snapshot, evidence)));
    section.append(details);
  }
  const commit = element('details', '', 'metadata');
  commit.append(element('summary', 'Commit details'));
  commit.append(element('p', `${snapshot.sha} · ${snapshot.date} · ${snapshot.subject}`));
  section.append(commit);
  return section;
}

function renderPassage(snapshot, evidence) {
  const article = element('article');
  article.append(element('h3', evidence.heading || evidence.path));
  const text = evidence.text.replace(/^#{1,6}\s+[^\n]+\n/, '').trim();
  article.append(element('blockquote', text || evidence.text));
  const links = element('div', '', 'source-links');
  const source = element('button', 'Open source');
  source.type = 'button';
  source.addEventListener('click', () => showSource(snapshot, evidence));
  links.append(source, element('span', `${evidence.path}:${evidence.first}–${evidence.last}`, 'metadata'));
  if (evidence.url) {
    const link = element('a', 'View on GitHub');
    link.href = evidence.url;
    links.append(link);
  }
  article.append(links);
  return article;
}

let demo = false;

function titleFor(selection) {
  if (demo && !selection.date) {
    if (selection.ref === 'v1') return 'Before the update · v1';
    if (selection.ref === 'v3') return 'After the update · v3';
  }
  if (selection.date) return `Docs as of ${selection.date}`;
  if (!selection.ref || selection.ref === 'HEAD') return 'Current commit';
  return `Version ${selection.ref}`;
}

function showExample(question) {
  $('question').value = question;
  $('ref').value = 'v1';
  $('date').value = '';
  $('other-ref').value = 'v3';
  $('other-date').value = '';
  $('compare').checked = true;
  $('comparison').hidden = false;
  $('search').requestSubmit();
}

$('download-example').addEventListener('click', () => showExample('How long do download links last?'));
$('outage-example').addEventListener('click', () => showExample('Who handles fulfillment outages?'));
$('compare').addEventListener('change', () => { $('comparison').hidden = !$('compare').checked; });
$('search').addEventListener('submit', async event => {
  event.preventDefault();
  if ($('submit').disabled) return;
  const shared = { q: $('question').value, method: $('method').value };
  const ref = { ref: $('ref').value, date: $('date').value };
  const other = $('compare').checked ? { ref: $('other-ref').value, date: $('other-date').value } : null;
  $('results').replaceChildren();
  $('submit').disabled = $('download-example').disabled = $('outage-example').disabled = true;
  $('status').textContent = 'Looking through the docs…';
  try {
    const selected = await request('api/search', { ...shared, ...ref });
    $('results').append(render(selected, titleFor(ref)));
    if (other) {
      const comparison = await request('api/search', { ...shared, ...other });
      $('results').append(render(comparison, titleFor(other)));
    }
    $('status').textContent = '';
  } catch (error) {
    $('status').textContent = error.message;
  } finally {
    $('submit').disabled = $('download-example').disabled = $('outage-example').disabled = false;
  }
});

request('api/options').then(options => {
  const labels = { keyword: 'Keyword', semantic: 'Semantic', hybrid: 'Hybrid' };
  $('method').replaceChildren(...options.methods.map(value => new Option(labels[value], value)));
  if (options.scope) {
    $('context').textContent = `Searching ${options.scope}`;
    $('context').hidden = false;
  }
  if (options.demo) {
    demo = true;
    $('context').textContent = 'Demo with example docs from a fictional service.';
    $('context').hidden = false;
    $('examples').hidden = false;
    showExample('How long do download links last?');
  }
}).catch(error => { $('status').textContent = error.message; });
