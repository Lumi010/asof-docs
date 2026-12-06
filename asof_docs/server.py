import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .repository import RepoError


WEB = Path(__file__).with_name('web')
STATIC = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'), '/app.js': ('app.js', 'text/javascript')}


def serve(search, port=8796, demo=False):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            port = self.server.server_port
            if self.headers.get('Host') not in {f'127.0.0.1:{port}', f'localhost:{port}'}:
                self.send_json(403, {'error': 'Open this page at its local address.'})
                return
            request = urlsplit(self.path)
            try:
                if request.path in STATIC:
                    path, kind = STATIC[request.path]
                    self.send_bytes(200, kind, (WEB / path).read_bytes())
                elif request.path == '/api/options':
                    self.send_json(200, {'methods': search.methods, 'demo': demo, 'scope': search.repo.prefix})
                elif request.path in {'/api/search', '/api/source'}:
                    params = parse_qs(request.query)

                    def value(name, default=''):
                        return params.get(name, [default])[0]

                    snapshot = search.repo.resolve(value('ref', 'HEAD').strip() or 'HEAD', value('date'))
                    if request.path == '/api/source':
                        payload = search.source(snapshot, value('path'))
                    else:
                        payload = search.search(value('q'), snapshot, value('method', 'keyword'))
                    self.send_json(200, payload)
                else:
                    self.send_json(404, {'error': 'Page not found.'})
            except (RepoError, RuntimeError) as error:
                self.send_json(400, {'error': str(error)})

        def send_json(self, code, value):
            self.send_bytes(code, 'application/json', json.dumps(value, ensure_ascii=False).encode('utf-8'))

        def send_bytes(self, code, kind, data):
            self.send_response(code)
            self.send_header('Content-Type', f'{kind}; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(data)

        def log_request(self, code='-', size='-'):
            pass  # The local console need not record queries in URL strings.

    with ThreadingHTTPServer(('127.0.0.1', port), Handler) as server:
        print(f'As-of Docs at http://127.0.0.1:{server.server_port}/', flush=True)
        server.serve_forever()
