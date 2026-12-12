from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import Settings
from .models import Message
from .pipeline import Triager
from .store import TicketStore

log = logging.getLogger("triage")


def cmd_run(args, settings: Settings) -> int:
    raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    messages = [Message.from_dict(m) for m in (raw if isinstance(raw, list) else [raw])]

    triager = Triager(settings, use_llm=False if args.offline else None)
    store = TicketStore(settings.db_path)
    log.info("triaging %d message(s) with %s", len(messages), triager.mode)

    results = []
    for msg in messages:
        result = triager.run(msg)
        store.save(msg, result)
        results.append(result.to_dict())
        log.info("%-8s %-11s %-6s %s", msg.id, result.category.value, result.priority.value, result.summary)
    store.close()

    out = json.dumps(results, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(out + "\n", encoding="utf-8")
        log.info("wrote %s", args.out)
    else:
        print(out)

    counts = Counter(r["category"] for r in results)
    log.info("done: %s", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return 0


def cmd_queue(args, settings: Settings) -> int:
    store = TicketStore(settings.db_path)
    rows = store.queue(category=args.category, limit=args.limit)
    store.close()
    if not rows:
        print("queue is empty")
        return 0
    for row in rows:
        who = row["contact_name"] or row["contact_email"] or "unknown"
        print(f"[{row['priority']:>6}] {row['category']:<11} {who:<22} {row['summary']}")
    return 0


def cmd_stats(args, settings: Settings) -> int:
    store = TicketStore(settings.db_path)
    print(json.dumps(store.stats(), indent=2))
    store.close()
    return 0


def cmd_serve(args, settings: Settings) -> int:
    triager = Triager(settings, use_llm=False if args.offline else None)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, {"ok": True, "mode": triager.mode})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/triage":
                return self._send(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                msg = Message.from_dict(json.loads(self.rfile.read(length) or b"{}"))
            except (ValueError, json.JSONDecodeError) as exc:
                return self._send(400, {"error": str(exc)})
            result = triager.run(msg)
            store = TicketStore(settings.db_path)  # sqlite connections aren't thread-safe
            store.save(msg, result)
            store.close()
            self._send(200, result.to_dict())

        def log_message(self, fmt, *a):
            log.info("%s %s", self.address_string(), fmt % a)

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    log.info("listening on http://%s:%d  (mode: %s)", args.host, args.port, triager.mode)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="triage", description="Triage inbound leads and support tickets.")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="triage messages from a JSON file")
    run.add_argument("input")
    run.add_argument("-o", "--out", help="write results to this file instead of stdout")
    run.add_argument("--offline", action="store_true", help="skip the LLM, use keyword rules")
    run.set_defaults(func=cmd_run)

    q = sub.add_parser("queue", help="show stored tickets, most urgent first")
    q.add_argument("--category")
    q.add_argument("--limit", type=int, default=20)
    q.set_defaults(func=cmd_queue)

    s = sub.add_parser("stats", help="ticket counts by category and priority")
    s.set_defaults(func=cmd_stats)

    srv = sub.add_parser("serve", help="HTTP endpoint for web forms / n8n / Zapier")
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8000)
    srv.add_argument("--offline", action="store_true")
    srv.set_defaults(func=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)-7s %(message)s",
        stream=sys.stderr,
    )
    return args.func(args, Settings.from_env())
