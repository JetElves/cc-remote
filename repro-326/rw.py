"""Scenario 4 (byte-identical rewrites) and 7 (mutations): same machine (warm index) and fresh (cold)."""
import asyncio, json, os, re, sys, uuid
import h
from h import *

MARK = re.compile(r"(?:USE|RES|TXT|THK|Q)\[[^\]]+\]")

def shape(name, compact):
    c = Chat(); p = pad(c)
    if compact: p = c.compact("cb", p)
    hu = c.u("human", p, "go")
    start = len(c.rows) - 1
    if name == "linear":
        a = c.a("call-a", hu, use("call-a", "TaskCreate")); ra = c.r("result-a", a, "call-a", task="11")
        ans = c.a("answer", ra, text("answer"), mid="m2")
        q = c.u("q2", ans, "two"); c.a("t2", q, text("two"), mid="m3")
    elif name == "branch":          # call-a -> result-a -> answer, call-b/result-b off chain
        a = c.a("call-a", hu, use("call-a")); b = c.a("call-b", a, use("call-b", "TaskCreate"))
        ra = c.r("result-a", a, "call-a"); c.r("result-b", b, "call-b", task="17")
        c.a("answer", ra, text("answer"), mid="m2")
    elif name == "interleaved":
        a = c.a("call-a", hu, use("call-a")); ra = c.r("result-a", a, "call-a")
        b = c.a("call-b", ra, use("call-b", "TaskCreate")); c.r("result-b", b, "call-b", task="17")
        c.a("answer", ra, text("answer"), mid="m2")
    elif name == "narration":
        a = c.a("call-a", hu, use("call-a")); m = c.a("mid", a, text("between")); b = c.a("call-b", m, use("call-b", "TaskCreate"))
        ra = c.r("result-a", a, "call-a"); c.r("result-b", b, "call-b", task="17")
        c.a("note", b, text("trail")); c.a("answer", ra, text("answer"), mid="m2")
    elif name == "abandoned":       # an edited prompt leaves a dead branch behind
        ans = c.a("answer", hu, text("answer"), mid="m2")
        d = c.u("dead-q", ans, "dead", dead=True); c.a("dead-a", d, text("dead"), mid="md", dead=True)
        q = c.u("live-q", ans, "live"); c.a("live-a", q, text("live"), mid="m3")
    elif name == "meta-tail":
        a = c.a("call-a", hu, use("call-a")); b = c.a("call-b", a, use("call-b", "TaskCreate"))
        ra = c.r("result-a", a, "call-a"); c.r("result-b", b, "call-b", task="17")
        n = c.u("next", ra, "pending"); c.meta("note", n)
    return c, start

async def state(sid, machine=None):
    machine = machine or h._mk_machine()[0]
    turns, errors = await browse(sid, 4, machine)
    blob = dump(turns)
    seq = list(dict.fromkeys(MARK.findall(blob)))
    ids = [(e["type"], e.get("tool_use_id")) for _, ev in turns for e in ev if e.get("type") in ("tool_use", "tool_result")]
    return {"marks": seq, "errors": errors, "dups": sorted({f"{a}:{b}" for a, b in ids if ids.count((a, b)) > 1})}

async def plan_on(machine, sid):
    try:
        async with machine._claude_plan_lock:
            await machine._recover_claude_plan(sid, refresh=True)
    except Exception as e:
        return f"error {type(e).__name__}: {e}"
    with machine._claude_plans._db() as db:
        data = machine._claude_plans._load(db, sid) or {}
    return [sorted((k, v.get("step"), v.get("status")) for k, v in (data.get("tasks") or {}).items()),
            (data.get("plan") or {}).get("document")]

def newsid(tag): return str(uuid.uuid5(uuid.NAMESPACE_URL, tag))
def drop(sid): os.remove(f"{h.CONFIG}/projects/-tmp/{sid}.jsonl")

async def rewrites(out):
    for name in ("linear", "branch", "interleaved", "narration", "abandoned", "meta-tail"):
        for compact in (False, True):
            c, start = shape(name, compact)
            tag = f"S4:{name}|compact={compact}"
            sid = newsid(tag); write(sid, c.rows)
            before = await state(sid); before_plan = await plan_on(h._mk_machine()[0], sid); drop(sid)
            spans = [(i, j) for i in range(start, len(c.rows)) for j in range(i + 1, len(c.rows) + 1)]
            spans.append((0, len(c.rows)))
            for i, j in spans:
                key = f"{tag}|copy={c.rows[i]['uuid']}..{c.rows[j-1]['uuid']}"
                extra = c.rows[i:j]
                sid = newsid(key)
                write(sid, c.rows + extra)
                cold = await state(sid); cold_plan = await plan_on(h._mk_machine()[0], sid); drop(sid)
                sid = newsid(key + "w"); write(sid, c.rows)
                m = h._mk_machine()[0]
                await state(sid, m); await plan_on(m, sid)
                write(sid, extra, append=True)
                warm = await state(sid, m); warm_plan = await plan_on(m, sid); drop(sid)
                out[key] = {"before": before, "before_plan": before_plan, "cold": cold, "cold_plan": cold_plan,
                            "warm": warm, "warm_plan": warm_plan}

async def mutations(out):
    # 7c: a plan call/receipt re-appended before new work
    c, _ = shape("linear", False)
    # 7d: terminal uuid re-appended under an equally long, previously inactive branch
    def forked():
        c = Chat(); p = pad(c); hu = c.u("human", p, "go")
        a = c.a("call-a", hu, {"type": "tool_use", "id": "call-a", "name": "ExitPlanMode", "input": {"plan": "USE[call-a]"}}, mid="ma")
        ra = c.r("result-a", a, "call-a")
        b = c.a("call-b", hu, use("call-b"), mid="mb"); rb = c.r("result-b", b, "call-b")
        c.a("answer", rb, text("answer"), mid="m2")
        return c, ra
    cases = []
    c, ra = forked()
    cases.append(("S7:reparent-tip", c.rows, [{**c.rows[-1], "parentUuid": ra}], None))
    c, _ = shape("linear", False)
    update = Chat(); 
    u1 = {"type": "tool_use", "id": "upd", "name": "TaskUpdate", "input": {"taskId": "11", "status": "completed"}}
    update.a("upd-c", c.rows[-1]["uuid"], u1, mid="mu"); update.r("upd-r", "upd-c", "upd")
    copies = [r for r in c.rows if r["uuid"] in ("call-a", "result-a")]
    cases.append(("S7:reappend-then-update", c.rows, copies + c.rows[-2:] + update.rows, None))
    for tail in ([], update.rows):
        cases.append((f"S7:inplace-same-length|append={bool(tail)}", c.rows, tail, ("USE[call-a]", "USE[call-z]")))
    for tag, rows, extra, patch in cases:
        sid = newsid(tag + "w"); path = write(sid, rows)
        m = h._mk_machine()[0]
        before = await state(sid, m); bp = await plan_on(m, sid)
        if patch:
            data = open(path, "rb").read().replace(patch[0].encode(), patch[1].encode())
            with open(path, "r+b") as f: f.write(data)
        write(sid, extra, append=True)
        warm = await state(sid, m); wp = await plan_on(m, sid)
        cold = await state(sid); cp = await plan_on(h._mk_machine()[0], sid)
        sdk = list(dict.fromkeys(MARK.findall(sdk_dump([json.loads(l) for l in open(path)]))))
        drop(sid)
        out[tag] = {"before": before, "before_plan": bp, "cold": cold, "cold_plan": cp, "warm": warm, "warm_plan": wp, "sdk_marks": sdk}

async def main():
    out = {}
    print("tree:", h.stream.__file__, file=sys.stderr)
    which = sys.argv[2]
    await (rewrites if which == "rewrites" else mutations)(out)
    json.dump(out, open(sys.argv[1], "w"), indent=1)

asyncio.run(main())
