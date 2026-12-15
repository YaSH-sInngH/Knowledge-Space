from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import socket

class Quiet(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        self.send_response(status)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

@contextmanager
def serving(handler):
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

class Origin(Quiet):
    def do_GET(self):
        if self.path != '/documents/7':
            self.reply(404, b'not found')
            return
        peer = self.headers.get('X-Forwarded-For', '')
        self.reply(200, f'Acme document 7; peer={peer}'.encode())

def proxy_handler(origin_port):
    class Proxy(Quiet):
        def do_GET(self):
            if self.path != '/api/documents/7':
                self.reply(404, b'no route')
                return
            upstream = HTTPConnection('127.0.0.1', origin_port, timeout=2)
            try:
                upstream.request('GET', '/documents/7', headers={
                    'X-Forwarded-For': self.client_address[0]})
                response = upstream.getresponse()
                body = response.read(4097)
                if len(body) > 4096:
                    raise ValueError('response too large')
                status = response.status
            except (OSError, HTTPException, ValueError):
                status, body = 502, b'upstream failure'
            finally:
                upstream.close()
            self.reply(status, body)
    return Proxy

with serving(Origin) as origin:
    with serving(proxy_handler(origin)) as edge:
        client = HTTPConnection('127.0.0.1', edge, timeout=3)
        client.request('GET', '/api/documents/7', headers={
            'X-Forwarded-For': '203.0.113.9'})
        response = client.getresponse()
        assert response.status == 200
        assert response.read() == b'Acme document 7; peer=127.0.0.1'
        client.close()
        client = HTTPConnection('127.0.0.1', edge, timeout=3)
        client.request('GET', '/missing')
        response = client.getresponse()
        assert response.status == 404 and response.read() == b'no route'
        client.close()
# A bound but non-listening socket gives a refused upstream connection.
with socket.socket() as unavailable:
    unavailable.bind(('127.0.0.1', 0))
    with serving(proxy_handler(unavailable.getsockname()[1])) as edge:
        client = HTTPConnection('127.0.0.1', edge, timeout=3)
        client.request('GET', '/api/documents/7')
        response = client.getresponse()
        assert response.status == 502 and response.read() == b'upstream failure'
        client.close()
print('forwarding, route rejection, header replacement, upstream failure passed')
