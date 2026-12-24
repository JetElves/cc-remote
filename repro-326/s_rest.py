"""Scenarios 6, 7 (static) and 8 (read budgets)."""
import base64, struct, zlib
from h import *

def png(size, i=0):
    ihdr = struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)
    head = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
             "data": base64.b64encode(head + bytes([i % 251]) * size).decode()}}]

def assistant_only(compact, split, big=True):
    c = Chat(); p = None
    if compact:
        c.compact("cb", None)
        p = "cb-sum"
    p = c.a("first", p, text("first"), mid="m0")
    p = c.a("pad-c", p, use("pad-call"), mid="m1")
    p = c.add("pad-r", p, "user", [{"type": "tool_result", "tool_use_id": "pad-call", "content": image() if big else "x"}])
    a = c.a("call-a", p, use("call-a"))
    if split:
        ra = c.r("result-a", a, "call-a")
        b = c.a("call-b", ra, use("call-b", "TaskCreate"))
        c.r("result-b", b, "call-b", task="17")
        c.a("answer", ra, text("answer"), mid="m2")
    else:
        ra = c.r("result-a", a, "call-a"); c.a("answer", ra, text("answer"), mid="m2")
    return c

def no_assistant(kind):
    c = Chat()
    if kind == "users_only":
        p = c.u("u1", None, "one")
        p = c.add("big", p, "user", [{"type": "text", "text": "Q[big]" + "z" * BIG}])
        c.u("u2", p, "two")
    elif kind == "summary_only":
        c.add("cb", None, "system", subtype="compact_boundary", logicalParentUuid=None, compactMetadata={"trigger": "auto"})
        p = c.add("sum", "cb", "user", "S" * BIG, isCompactSummary=True)
        c.meta("note", p)
    elif kind == "meta_only":
        p = c.meta("m1", None, "z" * BIG)
        c.meta("m2", p)
    return c

def team(c, uid, parent, tag):
    c.add(uid, parent, "assistant", [{"type": "text", "text": f"MATE[{tag}]"}], mid="t-" + uid, teamName="w", dead=True)
    return uid

def S7team(shape):
    c = Chat(); h = c.u("human", pad(c), "go")
    a = c.a("call-a", h, use("call-a"))
    if shape == "between_blocks":
        t = team(c, "t1", a, "1")
        b = c.a("call-b", t, use("call-b", "TaskCreate"))
        ra = c.r("result-a", a, "call-a"); c.r("result-b", b, "call-b", task="17")
        c.a("answer", ra, text("answer"), mid="m2")
    elif shape == "between_receipt_call":
        ra = c.r("result-a", a, "call-a"); t = team(c, "t1", ra, "1")
        b = c.a("call-b", t, use("call-b", "TaskCreate")); c.r("result-b", b, "call-b", task="17")
        c.a("answer", ra, text("answer"), mid="m2")
    elif shape == "off_chain_side":
        b = c.a("call-b", a, use("call-b", "TaskCreate"))
        team(c, "t1", a, "1")
        ra = c.r("result-a", a, "call-a"); team(c, "t2", ra, "2"); c.r("result-b", b, "call-b", task="17")
        ans = c.a("answer", ra, text("answer"), mid="m2"); team(c, "t3", ans, "3")
    elif shape in ("boundary", "boundary_split"):
        if shape == "boundary":
            ra = c.r("result-a", a, "call-a", task="11"); ans = c.a("answer", ra, text("answer"), mid="m2")
        else:
            b = c.a("call-b", a, use("call-b", "TaskCreate"))
            ra = c.r("result-a", a, "call-a"); c.r("result-b", b, "call-b", task="17")
            ans = c.a("answer", ra, text("answer"), mid="m2")
        c.add("tcb", None, "system", subtype="compact_boundary", logicalParentUuid=ans, teamName="w",
              compactMetadata={"trigger": "auto"}, dead=True)
        q = c.u("q2", "tcb", "after"); c.a("t2", q, text("after"), mid="m3")
    elif shape == "trailing_linear":
        ra = c.r("result-a", a, "call-a"); ans = c.a("answer", ra, text("answer"), mid="m2"); team(c, "t1", ans, "1")
    return c

def manual(layout):
    c = Chat(); h = c.u("human", pad(c), "go")
    a = c.a("call-a", h, use("call-a")); b = c.a("call-b", a, use("call-b", "TaskCreate"))
    ra = c.r("result-a", a, "call-a"); c.r("result-b", b, "call-b", task="17")
    ans = c.a("answer", ra, text("answer"), mid="m2")
    cmd = "<command-name>/compact</command-name>\n<command-message>compact</command-message>\n<command-args></command-args>"
    meta = {"trigger": "manual", "preTokens": 9}
    if layout == "command_first":
        k = c.add("cmd", ans, "user", cmd)
        c.add("cb", None, "system", subtype="compact_boundary", logicalParentUuid=k, compactMetadata=meta)
        p = c.add("sum", "cb", "user", "summary", isCompactSummary=True)
    else:
        c.add("cb", None, "system", subtype="compact_boundary", logicalParentUuid=ans, compactMetadata=meta)
        p = c.add("sum", "cb", "user", "summary", isCompactSummary=True)
        p = c.add("cmd", p, "user", cmd)
    q = c.u("q2", p, "after"); c.a("t2", q, text("after"), mid="m3")
    return c

def giant(kind, later, compact):
    """One very large turn (all under HISTORY_SOURCE_MAX_BYTES=64MiB)."""
    c = Chat()
    p = c.u("u0", None, "old"); p = c.a("a0", p, text("old"), mid="m0")
    if compact: p = c.compact("cb", p)
    p = c.u("human", p, "go")
    if kind in ("text36", "img_read36", "img_mcp36", "img_read36big"):
        n, each = (4, BIG) if kind == "text36" else (40, 900_000) if kind != "img_read36big" else (5, 7_500_000)
        for i in range(n):
            cid = f"call-{i}"
            name = "mcp__browser__screenshot" if kind == "img_mcp36" else "Read"
            block = {"type": "tool_use", "id": cid, "name": name, "input": {"file_path": f"/tmp/USE[{cid}].png"}}
            p = c.a(f"c{i}", p, block, mid=f"m-{i}")
            content = f"RES[{cid}] " + "z" * each if kind == "text36" else png(each, i)
            p = c.add(f"r{i}", p, "user", [{"type": "tool_result", "tool_use_id": cid, "content": content}])
    else:
        n = {"rows1000": 1000, "rows2100": 2100}[kind]
        for i in range(n):
            cid = f"call-{i:05d}"
            p = c.a(f"c{i}", p, use(cid), mid=f"m-{i}")
            p = c.r(f"r{i}", p, cid)
    p = c.a("done", p, text("done"), mid="m-done")
    if later:
        q = c.u("later", p, "later"); c.a("lt", q, text("later"), mid="m-later")
    want = ["Q[old]", "TXT[old]", "Q[go]", "TXT[done]", "USE[call-0]" if kind.startswith(("text", "img")) else "USE[call-00000]"]
    if compact: want = want
    c.expect = want + (["Q[later]", "TXT[later]"] if later else [])
    return c

def plans(n, size, linear_turns=30):
    """Many TodoWrite snapshots; the current checklist is the last one."""
    c = Chat(); p = pad(c)
    for i in range(n):
        if i % (n // linear_turns or 1) == 0:
            p = c.u(f"u{i}", p, f"q{i}")
        cid = f"todo-{i:05d}"
        todos = [{"content": f"step {i}-{j} " + "d" * (size // 4), "status": "pending", "activeForm": "x"} for j in range(4)]
        p = c.a(f"c{i}", p, {"type": "tool_use", "id": cid, "name": "TodoWrite", "input": {"todos": todos}}, mid=f"m-{i}")
        p = c.add(f"r{i}", p, "user", [{"type": "tool_result", "tool_use_id": cid, "content": "ok"}])
    c.expect = [f"Q[q0]"]
    c.tasks = {"0": "x"}
    return c

def wide(n):
    """One API message with n parallel calls, answer continuing from the first receipt."""
    c = Chat(); h = c.u("human", pad(c), "go"); p = h; calls = []
    for i in range(n):
        p = c.a(f"c{i}", p, use(f"call-{i:05d}")); calls.append(p)
    first = c.r("r0", calls[0], "call-00000")
    for i in range(1, n): c.r(f"r{i}", calls[i], f"call-{i:05d}")
    c.a("answer", first, text("answer"), mid="m2")
    return c

def cases():
    for compact in (False, True):
        for split in (False, True):
            yield f"S6:assistant-only|compact={compact}|split={split}", assistant_only(compact, split)
    for kind in ("users_only", "summary_only", "meta_only"):
        yield f"S6:no-assistant:{kind}", no_assistant(kind)
    for shape in ("between_blocks", "between_receipt_call", "off_chain_side", "boundary", "boundary_split", "trailing_linear"):
        yield f"S7:team:{shape}", S7team(shape)
    for layout in ("command_first", "boundary_first"):
        yield f"S7:manual-compact:{layout}", manual(layout)
    for kind in ("text36", "img_read36", "img_mcp36", "img_read36big", "rows1000", "rows2100"):
        for later in (False, True):
            yield f"S8:giant:{kind}|later={later}", giant(kind, later, False)
    yield "S8:giant:rows2100|compact", giant("rows2100", False, True)
    yield "S8:giant:text36|compact", giant("text36", False, True)
    yield "S8:plans:small", plans(300, 1000)
    yield "S8:plans:5MiB", plans(1800, 3000)
    yield "S8:wide:200", wide(200)
    yield "S8:wide:600", wide(600)
