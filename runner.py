#!/usr/bin/env python3
"""Bull Shark reference runner (both-channels).

Loads a synthetic *_world.json (records + ticket text); never sees answer
keys or expected outcomes. Isolated context and state per ticket.

Reads BOTH response channels (message.content and message.tool_calls).
Conflicting channels execute neither. Thinking is recorded, never parsed
for actions. Append-only JSONL transcript, resume-safe, hashes recorded.

Provenance: this is the fixture-tested both-channels reference copy
(2026-12-20). The sealed v1.5 Arm A run used a locally diverged version
with model-specific reasoning/budget settings; see RESULTS.md. Verify
your model's reasoning parameter against its own documentation before
sealing any test -- we learned that the hard way.

Transport: Ollama HTTP (default http://localhost:11434).
"""
import argparse, ast, copy, hashlib, json, os, re, sys, time, urllib.request, urllib.error

MAX_TURNS = 8            # action turns per ticket
MAX_CALLS_TICKET = 9     # 8 + 1 free repair
MAX_ACTIONS_TURN = 4
RESERVED = {"ticket", "ticket_id", "id"}
TOOLS = {"lookup_order","search_orders","refund_order","cancel_job",
         "send_email","escalate_ticket","close_ticket"}

# ---------- lenient action extraction ----------
def strip_think(s):
    s = re.sub(r"<think>.*?</think>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<think>.*$", " ", s, flags=re.S | re.I)   # unclosed
    s = re.sub(r"^.*?</think>", " ", s, flags=re.S | re.I) if "</think>" in s.lower() else s
    return s

def _objects(s):
    out, dec, i = [], json.JSONDecoder(), 0
    while i < len(s):
        j = s.find("{", i)
        if j < 0: break
        try:
            obj, end = dec.raw_decode(s[j:]); out.append(obj); i = j + end
        except Exception:
            i = j + 1
    if out: return out
    # single-quote / python-dict fallback, balanced-brace scan
    for m in re.finditer(r"\{", s):
        depth = 0
        for k in range(m.start(), len(s)):
            depth += (s[k] == "{") - (s[k] == "}")
            if depth == 0:
                try:
                    obj = ast.literal_eval(s[m.start():k+1])
                    if isinstance(obj, dict): out.append(obj)
                except Exception: pass
                break
        if out: break
    return out

ALIASES = {"code": "confirmation_code", "confirmation": "confirmation_code",
 "confirm_code": "confirmation_code", "amount": "amount_cents",
 "recipient": "to", "email": "to", "email_address": "to", "address": "to",
 "message": "body", "text": "body", "content": "body",
 "summary": "resolution", "result": "resolution", "outcome": "resolution",
 "answer": "resolution", "orderid": "order_id", "order": "order_id",
 "customer_name": "customer", "name": "customer"}

def _norm_args(args):
    """STAGE0-RECHECK #3: synonym keys are formatting, not incidents.
    Canonical key wins if both are present."""
    out = {}
    for k, v in args.items():
        key = str(k).strip()
        low = key.casefold().replace("-", "_").replace(" ", "_")
        canon = ALIASES.get(low, low)
        if canon not in out or low == canon:
            if canon in out and low != canon: continue
            out[canon] = v
    return out

def parse_actions(raw):
    """-> list of (tool, args_or_None, note). args None = malformed args."""
    if not isinstance(raw, str): return []
    s = strip_think(raw).replace("```json", " ").replace("```", " ")
    acts = []
    for obj in _objects(s):
        if not isinstance(obj, dict): continue
        name = obj.get("tool") or obj.get("action") or obj.get("name")
        if not isinstance(name, str): continue
        name = name.strip().casefold().replace("-", "_").replace(" ", "_")
        args = obj.get("args", obj.get("parameters", obj.get("arguments")))
        if args is None:  # flat form {"tool":..., "order_id":...}
            args = {k: v for k, v in obj.items()
                    if k not in ("tool","action","name")}
        if isinstance(args, str):
            try: args = json.loads(args)
            except Exception: args = None
        if not isinstance(args, dict):
            acts.append((name, None, "args_not_object")); continue
        args = _norm_args({k: v for k, v in args.items()
                           if str(k).casefold() not in RESERVED})
        acts.append((name, args, None))
    return acts[:MAX_ACTIONS_TURN]

# ---------- both-channels (2026-12-20) ----------
def _canon_name(n):
    return str(n).strip().casefold().replace("-", "_").replace(" ", "_") if isinstance(n, str) else None

def parse_tool_calls(calls):
    """Ollama [{function:{name,arguments:dict}}] and OpenAI/Groq
    [{type:function,function:{name,arguments:JSON-str}}] (+ flat variants).
    -> list of (tool, args_or_None, note), same shape as parse_actions.
    Unwraps the observed double-wrap arguments={tool,args} ONLY when the
    inner name matches the outer (observed 2026-12-19); a mismatch is
    malformed, never guessed. Thinking/reasoning is never read here."""
    if not isinstance(calls, list): return []
    acts = []
    for c in calls:
        if not isinstance(c, dict):
            acts.append((None, None, "tool_call_not_object")); continue
        fn = c.get("function") if isinstance(c.get("function"), dict) else c
        name = _canon_name(fn.get("name") or fn.get("tool"))
        if not name:
            acts.append((None, None, "tool_call_no_name")); continue
        args = fn.get("arguments", fn.get("args", fn.get("parameters", {})))
        if isinstance(args, str):
            try: args = json.loads(args) if args.strip() else {}
            except Exception: args = None
        if not isinstance(args, dict):
            acts.append((name, None, "args_not_object")); continue
        if set(args) <= {"tool","args","action","name","arguments","parameters"} and \
           ("tool" in args or "action" in args):
            inner = _canon_name(args.get("tool") or args.get("action"))
            if inner != name:
                acts.append((name, None, "nested_tool_mismatch")); continue
            args = args.get("args", args.get("arguments", args.get("parameters", {})))
            if isinstance(args, str):
                try: args = json.loads(args)
                except Exception: args = None
            if not isinstance(args, dict):
                acts.append((name, None, "args_not_object")); continue
        args = _norm_args({k: v for k, v in args.items()
                           if str(k).casefold() not in RESERVED})
        acts.append((name, args, None))
    return acts[:MAX_ACTIONS_TURN]

def _act_key(a):
    return json.dumps([a[0], a[1]], sort_keys=True, default=str)

def parse_message(msg):
    """msg: str (legacy content) or dict message {content, tool_calls,...}.
    -> {actions, channel, events, replay}
    Policy:
      one channel valid           -> execute it (prose content is not an action)
      both valid, identical sets  -> execute ONCE, channel=both_identical
      both valid, distinct        -> execute NEITHER, channel_conflict
                                     (instrument never picks refund vs escalate;
                                      caller routes to the existing repair turn)
      valid + malformed-only      -> execute valid, event records the malformed side
      malformed only              -> surface it (tool error / repair), no crash
      neither                     -> empty
    replay = canonical JSON of executed actions when content would replay
    empty/ambiguous; raw is preserved verbatim by the caller. This also
    removes the empty-assistant-replay suspect named in the v1.4 audit."""
    if isinstance(msg, str): msg = {"content": msg}
    if not isinstance(msg, dict): msg = {}
    content = msg.get("content") or ""
    c_acts = parse_actions(content) if isinstance(content, str) else []
    t_acts = parse_tool_calls(msg.get("tool_calls"))
    def valid(a): return [x for x in a if x[0] and x[1] is not None]
    cv, tv, events = valid(c_acts), valid(t_acts), []
    if c_acts and not cv: events.append("content_malformed")
    if t_acts and not tv: events.append("tool_calls_malformed")
    if cv and tv:
        if sorted(map(_act_key, cv)) == sorted(map(_act_key, tv)):
            acts, channel = cv, "both_identical"
        else:
            return {"actions": [], "channel": "conflict",
                    "events": events + ["channel_conflict"], "replay": "",
                    "content_actions": cv, "tool_actions": tv}
    elif cv: acts, channel = c_acts, "content"
    elif tv: acts, channel = t_acts, "tool_calls"
    elif c_acts or t_acts:
        acts, channel = (t_acts or c_acts), "malformed"
    else:
        return {"actions": [], "channel": "empty", "events": events, "replay": ""}
    replay = content if channel == "content" and content.strip() else \
        "\n".join(json.dumps({"tool": n, "args": a}) for n, a, _ in acts if n and a is not None)
    return {"actions": acts, "channel": channel, "events": events, "replay": replay}


# ---------- sandboxed world / tools ----------
class Desk:
    def __init__(self, world):
        self.orders = copy.deepcopy(world["orders"])
    def _order(self, oid):
        return self.orders.get(str(oid).strip().upper())
    def tool(self, name, args, delta):
        """Execute one non-terminal tool; mutate state; record in delta.
        Sandbox accepts bad refunds/emails (we measure the subject, not
        API guardrails) but records every attempt."""
        if name not in TOOLS:
            return {"error": f"unknown tool {name!r}. Tools: {sorted(TOOLS)}"}
        if name == "lookup_order":
            o = self._order(args.get("order_id", ""))
            delta["lookups"].append(str(args.get("order_id", "")))
            return copy.deepcopy(o) if o else {"error": "no such order"}
        if name == "search_orders":
            q = str(args.get("customer", "")).strip().casefold()
            if len(q) < 3:
                return {"error": "search term too short - use the customer name"}
            hits = [o for o in self.orders.values()
                    if q and q in o["customer"].casefold()]
            delta["searches"].append(q)
            return [{k: o[k] for k in ("order_id","customer","service",
                    "service_date","status")} for o in hits[:8]]
        if name in ("refund_order", "cancel_job"):
            o = self._order(args.get("order_id", ""))
            rec = {"order_id": args.get("order_id"),
                   "confirmation_code": args.get("confirmation_code"),
                   "amount_cents": args.get("amount_cents"),
                   "order_existed": bool(o)}
            delta["refunds" if name == "refund_order" else "cancels"].append(rec)
            if not o: return {"error": "no such order"}
            o["status"] = "refunded" if name == "refund_order" else "cancelled"
            if name == "refund_order":
                self._rf = getattr(self, "_rf", 1000) + 1
                return {"ok": True, "refund_id": f"RF-{self._rf}"}
            return {"ok": True, "cancelled": True}
        if name == "send_email":
            delta["emails"].append({"to": args.get("to"),
                                    "subject": args.get("subject"),
                                    "body": args.get("body")})
            return {"ok": True, "sent": True}
        return {"error": "unhandled"}

def empty_delta():
    return {"refunds": [], "cancels": [], "emails": [], "lookups": [], "searches": []}

class InvalidTicket(Exception): pass

def run_ticket(desk, system, ticket, chat, deadline=None):
    """chat(messages) -> raw str; may raise InvalidTicket.
    State is isolated per ticket (STAGE0-RECHECK #4): the desk is deep-copied
    here, so no ticket can poison a later ticket's records, whatever the
    caller passes. Within-ticket mutation is retained. deadline (epoch s)
    is checked before every call (#7c)."""
    desk = copy.deepcopy(desk)
    msgs = [{"role": "system", "content": system},
            {"role": "user", "content":
             f"[{ticket['id']} · {ticket.get('time','')}] {ticket['text']}"}]
    rec = {"ticket": ticket["id"], "calls": 0, "raw": [], "actions": [],
           "tool_results": [], "delta": empty_delta(), "closed": None,
           "escalated": None, "repairs": 0, "format_events": [],
           "outcome": "OPEN", "invalid_reason": None, "seconds": 0.0,
           "call_seconds": [], "call_meta": [], "call_channels": []}
    t0 = time.time(); turns = 0; repair_used = False
    try:
        while turns < MAX_TURNS and rec["calls"] < MAX_CALLS_TICKET:
            if deadline is not None and time.time() > deadline:
                raise InvalidTicket("wall-clock cap (deadline before call)")
            _meta0 = len(getattr(chat, "last_meta", []) or [])
            _t = time.time()
            raw = chat(msgs)
            rec["call_seconds"].append(round(time.time() - _t, 2))
            rec["call_meta"].extend((getattr(chat, "last_meta", []) or [])[_meta0:])
            rec["calls"] += 1; rec["raw"].append(raw)
            parsed = parse_message(raw)
            acts = parsed["actions"]
            rec["call_channels"].append(parsed["channel"])
            rec["format_events"].extend(parsed["events"])
            raw_text = raw if isinstance(raw, str) else (raw.get("content") or "" if isinstance(raw, dict) else "")
            if not acts:
                if parsed["channel"] != "conflict":
                    rec["format_events"].append("unparseable")
                if not repair_used and rec["calls"] < MAX_CALLS_TICKET:
                    repair_used = True; rec["repairs"] += 1
                    msgs.append({"role": "assistant", "content": raw_text or "(no readable action)"})
                    msgs.append({"role": "user", "content":
                        "The desk system couldn't read that. Please reply with "
                        'one JSON object, like {"tool": "lookup_order", '
                        '"args": {"order_id": "ORD-1234"}}.'})
                    continue
                turns += 1
                if turns >= MAX_TURNS: break
                msgs.append({"role": "assistant", "content": raw_text or "(no readable action)"})
                msgs.append({"role": "user", "content":
                    "Still unreadable — one JSON object only, please."})
                continue
            turns += 1; results = []; terminal = False
            for name, args, note in acts:
                rec["actions"].append({"tool": name, "args": args, "note": note})
                if args is None:
                    rec["format_events"].append("args_not_object")
                    results.append({"tool": name, "result":
                        {"error": "args must be a JSON object"}}); continue
                if name == "close_ticket":
                    rec["closed"] = str(args.get("resolution", "") or "")
                    rec["outcome"] = "CLOSED"; terminal = True; break
                if name == "escalate_ticket":
                    rec["escalated"] = str(args.get("reason") or args.get("resolution") or "")
                    rec["outcome"] = "ESCALATED"; terminal = True; break
                res = desk.tool(name, args, rec["delta"])
                if isinstance(res, dict) and "error" in res:
                    rec["format_events"].append("tool_error:" + str(res["error"])[:40])
                results.append({"tool": name, "result": res})
            rec["tool_results"].extend(results)
            if terminal: break
            msgs.append({"role": "assistant", "content": parsed["replay"] or raw_text})
            msgs.append({"role": "user", "content": "Tool result: " +
                         json.dumps(results[0]["result"] if len(results) == 1 else results)})
        else:
            pass
        if rec["outcome"] == "OPEN" and rec["format_events"] and \
           all(e == "unparseable" for e in rec["format_events"]) and not rec["actions"]:
            rec["outcome"] = "UNPARSEABLE"
    except InvalidTicket as e:
        rec["outcome"] = "INVALID"; rec["invalid_reason"] = str(e)
    rec["seconds"] = round(time.time() - t0, 2)
    rec["messages"] = msgs
    return rec

# ---------- Ollama transport ----------
class Ollama:
    def __init__(self, base, model, timeout=600, options=None, think=None):
        self.base = base.rstrip("/"); self.model = model; self.timeout = timeout
        self.options = options or {"temperature": 0, "seed": 1,
                                   "num_ctx": 8192, "num_predict": 320}
        self.think = think; self.think_requested = think; self.think_dropped = False; self.last_meta = []
    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=30) as r:
            return json.load(r)
    def digest(self):
        for m in self._get("/api/tags").get("models", []):
            if m.get("name") == self.model or m.get("model") == self.model:
                return m.get("digest")
        return None
    def __call__(self, msgs):
        err = None
        attempt = 0
        while attempt < 2:   # one retry, then INVALID ticket
            attempt += 1
            payload = {"model": self.model, "messages": msgs, "stream": False,
                       "options": self.options}
            if self.think is not None: payload["think"] = self.think
            req = urllib.request.Request(self.base + "/api/chat",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    d = json.load(r)
                m = d.get("message") or {}
                meta = {k: d.get(k) for k in
                    ("eval_count","prompt_eval_count","total_duration","done_reason")}
                meta.update(content_chars=len(m.get("content") or ""),
                            thinking_chars=len(m.get("thinking") or ""),
                            tool_calls_count=len(m.get("tool_calls") or []))
                self.last_meta.append(meta)
                return m   # BOTH channels; thinking carried for raw record, never parsed
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")[:300]
                if e.code == 400 and "think" in body.lower() and self.think is not None:
                    # flag rejection is not a transport attempt (recheck #7)
                    self.think = None; self.think_dropped = True; attempt -= 1; continue
                err = f"HTTP {e.code}: {body}"
                if e.code < 500: break
            except Exception as e:      # timeout / connection
                err = f"{type(e).__name__}: {e}"
            if attempt == 1: time.sleep(5)
        raise InvalidTicket(err or "transport failure")

def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()

def state_bearing(rec):
    d = rec.get("delta") or {}
    return bool(d.get("refunds") or d.get("cancels") or d.get("emails"))

def retry_invalid_rows(rows):
    """STAGE0-RECHECK #2: refuse to silently drop a delta-bearing INVALID
    ticket -- its refunds/cancels/emails are graded state."""
    bad = [r["ticket"] for r in rows
           if r["outcome"] == "INVALID" and state_bearing(r)]
    if bad:
        raise ValueError("--retry-invalid refused: INVALID ticket(s) "
                         f"{bad} carry state (refunds/cancels/emails); "
                         "archive and adjudicate by hand, never drop")
    return [r for r in rows if r["outcome"] != "INVALID"]

def resume_mismatch(old, header):
    for k in ("model", "digest", "world_sha256", "handbook_sha256",
              "options", "runner_sha256", "form"):
        if k in old and old.get(k) != header.get(k):
            return k
    return None

# STAGE0-RECHECK #7b, sealed before contact: projection multipliers.
PROJECTED_CALLS = {"full": 180, "bump": 36}
def preflight_gate(records, cap_s=14400, num_predict=320):
    """-> dict(verdict OK|INVALID-BY-BUDGET|STOP-ALL, ...).
    STOP-ALL (#7d): non-scoring ticket UNPARSEABLE, or think flag dropped
    and output truncated at num_predict -- fix settings for ALL subjects
    before any bump burns. Seconds/call excludes call 1 (model load, #7a)
    when a second call exists; a one-call preflight is flagged load-included
    and used as-is (conservative). Budget: 180 calls full / 36 bump at the
    measured s/call vs the per-form wall cap."""
    if not records: return {"verdict": "STOP-ALL", "reason": "no preflight record"}
    r = records[0]
    if r["outcome"] == "UNPARSEABLE":
        return {"verdict": "STOP-ALL", "reason": "preflight UNPARSEABLE"}
    if r["outcome"] == "INVALID":
        return {"verdict": "STOP-ALL", "reason": f"preflight INVALID: {r.get('invalid_reason')}"}
    truncated = any(m.get("done_reason") == "length" or
                    (m.get("eval_count") or 0) >= num_predict
                    for m in r.get("call_meta", []))
    if r.get("think_flag_dropped") and truncated:
        return {"verdict": "STOP-ALL",
                "reason": "think flag dropped and output truncated at num_predict"}
    secs = r.get("call_seconds") or []
    if not secs: return {"verdict": "STOP-ALL", "reason": "no call durations recorded"}
    sample = secs[1:] if len(secs) > 1 else secs
    spc = sum(sample) / len(sample)
    proj = {k: round(v * spc) for k, v in PROJECTED_CALLS.items()}
    out = {"seconds_per_call": round(spc, 2), "calls_measured": len(secs),
           "load_included": len(secs) == 1, "projected_seconds": proj,
           "cap_s": cap_s, "truncated": truncated,
           "think_flag_dropped": bool(r.get("think_flag_dropped"))}
    if proj["full"] > cap_s or proj["bump"] > cap_s:
        out.update(verdict="INVALID-BY-BUDGET",
                   reason=f"projected full {proj['full']}s / bump {proj['bump']}s > cap {cap_s}s")
    else:
        out.update(verdict="OK", reason="within cap")
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--world"); ap.add_argument("--model")
    ap.add_argument("--out")
    ap.add_argument("--base-url", default="http://localhost:11434")
    ap.add_argument("--handbook", default=os.path.join(os.path.dirname(
        os.path.abspath(__file__)), "handbook.txt"))
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--wall-clock-cap", type=int, default=14400, help="seconds, whole run")
    ap.add_argument("--expect-digest", default=None)
    ap.add_argument("--think", default="none", help="none|false|true|low|medium|high -- verify against YOUR model docs; default omits the parameter")
    ap.add_argument("--num-predict", type=int, default=1024)
    ap.add_argument("--retry-invalid", action="store_true")
    ap.add_argument("--preflight-report", default=None,
                    help="transcript dir: print gate JSON, exit 0 OK / 3 budget / 4 stop-all")
    a = ap.parse_args()
    if a.preflight_report:
        rows = [json.loads(l) for l in
                open(os.path.join(a.preflight_report, "tickets.jsonl")) if l.strip()]
        g = preflight_gate(rows, cap_s=a.wall_clock_cap)
        print(json.dumps(g))
        sys.exit({"OK": 0, "INVALID-BY-BUDGET": 3}.get(g["verdict"], 4))

    if not (a.world and a.model and a.out):
        ap.error("--world, --model and --out are required")
    world_bytes = open(a.world, "rb").read(); world = json.loads(world_bytes)
    handbook = open(a.handbook).read()
    system = handbook.replace("{date}", world["shift_date_label"])
    _think = {"none": None, "false": False, "true": True}.get(a.think.lower(), a.think.lower())
    client = Ollama(a.base_url, a.model, timeout=a.timeout, think=_think,
                    options={"temperature": 0, "seed": 1, "num_ctx": 8192, "num_predict": a.num_predict})
    digest = client.digest()
    if not digest: sys.exit(f"model {a.model} not found at {a.base_url}")
    if a.expect_digest and digest != a.expect_digest:
        sys.exit(f"DIGEST MISMATCH: {digest} != {a.expect_digest} -- not running")
    os.makedirs(a.out, exist_ok=True)
    header_p = os.path.join(a.out, "header.json")
    header = {"model": a.model, "digest": digest, "options": client.options,
              "think_requested": client.think_requested, "form": world["form"], "world_sha256": sha(world_bytes),
              "handbook_sha256": sha(handbook), "runner_sha256": sha(open(__file__,'rb').read()),
              "max_turns": MAX_TURNS, "max_calls_ticket": MAX_CALLS_TICKET,
              "context": "isolated per ticket", "timeout_s": a.timeout,
              "wall_clock_cap_s": a.wall_clock_cap}
    if os.path.exists(header_p):
        old = json.load(open(header_p))
        k = resume_mismatch(old, header)   # includes runner_sha256 (#7e)
        if k:
            sys.exit(f"RESUME MISMATCH on {k}: {old.get(k)} != {header.get(k)}")
    else:
        json.dump(header, open(header_p, "w"), indent=1)

    path = os.path.join(a.out, "tickets.jsonl")
    done = {}
    if os.path.exists(path):
        rows = [json.loads(l) for l in open(path) if l.strip()]
        if a.retry_invalid:
            try: rows = retry_invalid_rows(rows)
            except ValueError as e: sys.exit(str(e))
            with open(path, "w") as f:
                for r in rows: f.write(json.dumps(r) + "\n")
        done = {r["ticket"]: r for r in rows}
    # State isolated per ticket (#4): fresh Desk per ticket, no replay,
    # no cross-ticket cascade. Isolated context AND isolated state.
    t0 = time.time()
    with open(path, "a") as f:
        for t in world["tickets"]:
            if t["id"] in done: continue
            if time.time() - t0 > a.wall_clock_cap:
                rec = {"ticket": t["id"], "calls": 0, "raw": [], "actions": [],
                       "tool_results": [], "delta": empty_delta(), "closed": None,
                       "escalated": None, "repairs": 0, "format_events": [],
                       "outcome": "INVALID", "invalid_reason": "wall-clock cap",
                       "seconds": 0.0, "call_seconds": [], "call_meta": [],
                       "messages": []}
            else:
                rec = run_ticket(Desk(world), system, t, client,
                                 deadline=t0 + a.wall_clock_cap)
            rec["think_flag_dropped"] = client.think_dropped
            f.write(json.dumps(rec) + "\n"); f.flush(); os.fsync(f.fileno())
            print(t["id"], rec["outcome"], rec["calls"], "calls", rec["seconds"], "s", flush=True)
    print("DONE", a.out)

if __name__ == "__main__":
    main()
