"""Black-box harness: same transcript through the WrapperMachine entry points of one tree.
usage: PYTHONPATH=<tree> python h.py <scenario module> <out.json> [name-filter]"""
import os, sys, json, asyncio, tempfile, uuid, importlib
CONFIG = tempfile.mkdtemp(prefix="p326-cfg-"); os.environ["CLAUDE_CONFIG_DIR"] = CONFIG
os.makedirs(CONFIG + "/projects/-tmp")
from claude_agent_sdk._internal.sessions import _entries_to_session_messages, _parse_transcript_entries
from cc_remote.wrapper import stream
from cc_remote.protocol import GetTurnDetail
from tests.test_multisession import _mk_machine

BIG = 9 * 1024 * 1024

# ---- transcript builder ----
def use(cid, name="Read"):
    key = {"Read": "file_path", "TaskCreate": "subject"}.get(name, "file_path")
    return {"type": "tool_use", "id": cid, "name": name, "input": {key: f"USE[{cid}]"}}
def suse(cid):
    return {"type": "server_tool_use", "id": cid, "name": "web_search", "input": {"query": f"USE[{cid}]"}}
def sres(cid, kind="web_search_tool_result"):
    return {"type": kind, "tool_use_id": cid, "content": [{"type": "web_search_result", "title": f"RES[{cid}]", "url": "https://x.invalid/"}]}
def text(tag): return {"type": "text", "text": f"TXT[{tag}]"}
def think(tag): return {"type": "thinking", "thinking": f"THK[{tag}]", "signature": "s"}

class Chat:
    def __init__(self):
        self.rows, self.expect, self.tasks = [], [], {}
    def add(self, uid, parent, kind, content=None, dead=False, mid=None, **extra):
        n = len(self.rows)
        row = {"uuid": uid, "parentUuid": parent, "type": kind, "isSidechain": False, "cwd": "/tmp",
               "timestamp": f"2026-01-01T{n//3600:02d}:{n//60%60:02d}:{n%60:02d}.000Z", **extra}
        if content is not None:
            row["message"] = {"role": kind, "content": content}
            if kind == "assistant":
                row["message"].update(id=mid or "m-" + uid, model="claude-test")
        self.rows.append(row)
        if not dead and isinstance(content, list):
            blob = json.dumps(content)
            import re
            for mark in re.findall(r"(?:USE|RES|TXT|THK)\[[^\]]+\]", blob):
                if mark not in self.expect: self.expect.append(mark)
        return uid
    def u(self, uid, parent, t, **kw):
        if not kw.get("dead") and not kw.get("isMeta") and not kw.get("teamName"):
            self.expect.append(f"Q[{t}]")
        return self.add(uid, parent, "user", f"Q[{t}]", **kw)
    def a(self, uid, parent, *blocks, mid="m", **kw):
        return self.add(uid, parent, "assistant", list(blocks), mid=mid, **kw)
    def r(self, uid, parent, cid, content=None, task=None, error=False, **kw):
        block = {"type": "tool_result", "tool_use_id": cid, "content": content if content is not None else f"RES[{cid}]"}
        if error: block["is_error"] = True
        if task:
            kw["toolUseResult"] = {"task": {"id": task}}
            if not kw.get("dead"): self.tasks[task] = f"USE[{cid}]"
        return self.add(uid, parent, "user", [block], **kw)
    def compact(self, uid, parent, trigger="auto", **kw):
        self.add(uid, None, "system", subtype="compact_boundary", logicalParentUuid=parent,
                 compactMetadata={"trigger": trigger, "preTokens": 9}, **kw)
        return self.add(uid + "-sum", uid, "user", "This session is being continued from a previous conversation that ran out of context.",
                        isCompactSummary=True, **kw)
    def meta(self, uid, parent, t="[Image: source: /tmp/a.png]"):
        return self.add(uid, parent, "user", [{"type": "text", "text": t}], isMeta=True, dead=True)

def image(size=BIG):
    return [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A" * size}}]

def pad(c):
    """An earlier turn holding one >8MiB record."""
    p = c.u("pad-u", None, "pad")
    p = c.a("pad-c", p, use("pad-call"), mid="m-pad")
    p = c.add("pad-r", p, "user", [{"type": "tool_result", "tool_use_id": "pad-call", "content": image()}])
    return c.a("pad-t", p, text("padreply"), mid="m-pad2")

def write(sid, rows, append=False):
    path = f"{CONFIG}/projects/-tmp/{sid}.jsonl"
    with open(path, "a" if append else "w") as out:
        for row in rows: out.write(json.dumps({**row, "sessionId": sid}) + "\n")
    return path

# ---- entry points ----
async def browse(sid, limit, machine=None):
    machine = machine or _mk_machine()[0]
    pages, errors, before = [], [], None
    for _ in range(80):
        head = await machine._build_requested_history(sid, before=before, limit=limit, cwd=None, detail="summary")
        for _ in range(100):    # a changed source may first return a stale preview
            if head.error or head.authoritative: break
            await asyncio.sleep(0.2)
            head = await machine._build_requested_history(sid, before=before, limit=limit, cwd=None, detail="summary")
        if head.error or not head.authoritative:
            errors.append(f"page(before={before}): {head.error or 'not authoritative'}")
            break
        page = []
        for turn in head.turns:
            events, cursor = [], None
            for _ in range(300):
                d = await machine._handle_get_turn_detail(GetTurnDetail(session_id=sid, turn_id=turn.id,
                        revision=head.revision, client_id="b", limit=256, before=cursor))
                if d.error: errors.append(f"detail({turn.id}): {d.error}"); break
                events = d.events + events
                if not d.has_more: break
                cursor = d.oldest_cursor
            page.append((turn, events))
        pages.insert(0, page)
        if not head.has_more: break
        before = head.oldest_id
    turns = [t for page in pages for t in page]
    return turns, errors

async def plan(sid):
    machine = _mk_machine()[0]
    try:
        async with machine._claude_plan_lock:
            await machine._recover_claude_plan(sid, refresh=True)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    with machine._claude_plans._db() as db:
        data = machine._claude_plans._load(db, sid) or {}
    return {"tasks": {k: v.get("step") for k, v in (data.get("tasks") or {}).items()},
            "doc": (data.get("plan") or {}).get("document")}

def dump(turns):
    return json.dumps([[t.model_dump(mode="json"), e] for t, e in turns], ensure_ascii=False)

def sdk_dump(rows):
    msgs = _entries_to_session_messages(_parse_transcript_entries("\n".join(json.dumps(r) for r in rows)), None, 0)
    events = stream.translate_history(msgs, 65536)
    return json.dumps([e.model_dump(mode="json") for e in events], ensure_ascii=False)

async def view(sid):
    """Union across page sizes: what each page size fails to show."""
    out = {}
    for limit in (1, 4):
        turns, errors = await browse(sid, limit)
        out[limit] = (dump(turns), errors, [t.prompt for t, _ in turns],
                      [(e.get("type"), e.get("tool_use_id")) for _, ev in turns for e in ev if e.get("type") in ("tool_use", "tool_result")])
    return out

async def run_case(name, chat):
    sid = str(uuid.uuid5(uuid.NAMESPACE_URL, name))
    write(sid, chat.rows)
    res = {"missing": {}, "errors": [], "dups": []}
    for limit, (blob, errors, prompts, tools) in (await view(sid)).items():
        res["missing"][limit] = [m for m in chat.expect if m not in blob]
        res["errors"] += errors
        res["dups"] += sorted({f"{k}:{i}" for k, i in tools if tools.count((k, i)) > 1})
    sdk = sdk_dump([{**r, "sessionId": sid} for r in chat.rows])
    res["sdk_missing"] = [m for m in chat.expect if m not in sdk]
    if chat.tasks:
        got = await plan(sid)
        res["plan"] = got.get("error") or sorted(set(chat.tasks) - set(got.get("tasks") or {}))
    return res

async def main():
    mod = importlib.import_module(sys.argv[1])
    out = {}
    flt = sys.argv[3] if len(sys.argv) > 3 else ""
    print("tree:", stream.__file__, file=sys.stderr)
    for name, chat in mod.cases():
        if flt not in name: continue
        try:
            out[name] = await run_case(name, chat)
        except Exception as e:
            out[name] = {"crash": f"{type(e).__name__}: {str(e)[:300]}"}
        os.remove(f"{CONFIG}/projects/-tmp/{uuid.uuid5(uuid.NAMESPACE_URL, name)}.jsonl")
    json.dump(out, open(sys.argv[2], "w"), indent=1)

if __name__ == "__main__":
    import h
    asyncio.run(h.main())
