"""Exercise scene URI handling with mocked HTTP and filesystem callbacks only."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/code-built-3d/scripts/serve.mjs"
HARNESS = r"""
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const { serve } = await import(process.argv[1]);
const requests = JSON.parse(process.argv[2]);
let handler;
const calls = [];
const originals = { createServer: http.createServer, existsSync: fs.existsSync, readFile: fs.readFile };
http.createServer = callback => {
  handler = callback;
  return {
    listen(_port, _host, ready) { ready(); },
    address() { return { port: 12345 }; },
    close() {},
  };
};
fs.existsSync = file => {
  calls.push(['exists', path.basename(file)]);
  return false;
};
fs.readFile = (file, done) => {
  const name = path.basename(file);
  calls.push(['read', name]);
  if (name.includes('\0')) throw new TypeError('invalid synthetic filesystem path');
  if (name === 'missing.txt') return done({ code: 'ENOENT' });
  return done(null, Buffer.from('fixture'));
};

try {
  await serve('mock-scene');
  const results = [];
  for (const url of requests) {
    const result = await new Promise(resolve => {
      let status, headers;
      try {
        handler({ url }, {
          writeHead(code, fields) { status = code; headers = fields; return this; },
          end(body) { resolve({ status, type: headers?.['content-type'] ?? null, body: String(body ?? '') }); },
        });
      } catch (error) {
        resolve({ threw: error.name });
      }
    });
    results.push(result);
  }
  console.log(JSON.stringify({ results, calls }));
} finally {
  http.createServer = originals.createServer;
  fs.existsSync = originals.existsSync;
  fs.readFile = originals.readFile;
}
"""


@unittest.skipUnless(shutil.which("node"), "requires Node")
class SceneServerUriTests(unittest.TestCase):
    def run_requests(self, urls):
        result = subprocess.run(
            ["node", "--input-type=module", "-e", HARNESS, SCRIPT.as_uri(), json.dumps(urls)],
            capture_output=True, text=True, check=True, timeout=10,
        )
        return json.loads(result.stdout)

    def test_malformed_uri_never_reaches_filesystem_or_throws(self):
        urls = ["/%", "/%ZZ", "/%E0%A4%A", "/null%00name.js", "http://["]
        report = self.run_requests(urls)
        for url, result in zip(urls, report["results"]):
            with self.subTest(url=url):
                self.assertEqual(result, {"status": 400, "type": None, "body": "bad request"})
        self.assertEqual(report["calls"], [])

    def test_well_formed_uri_keeps_decoding_content_type_and_not_found(self):
        report = self.run_requests(["/demo.html?cache=1", "/two%20words.js", "/missing.txt"])
        self.assertEqual(report["results"], [
            {"status": 200, "type": "text/html; charset=utf-8", "body": "fixture"},
            {"status": 200, "type": "text/javascript", "body": "fixture"},
            {"status": 404, "type": None, "body": "not found"},
        ])
        self.assertEqual(report["calls"], [
            ["exists", "demo.html"], ["read", "demo.html"],
            ["exists", "two words.js"], ["read", "two words.js"],
            ["exists", "missing.txt"], ["read", "missing.txt"],
        ])
