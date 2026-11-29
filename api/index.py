from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

from server import send_api_response


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        args = parse_qs(request.query)
        endpoint = args.pop('endpoint', [''])[0]
        path = '/api/' + endpoint if endpoint else request.path
        send_api_response(self, path, args)
