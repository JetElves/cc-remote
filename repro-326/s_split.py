"""Scenarios 1,2,3,5: split assistant replies. Every row below is real history that happened."""
from h import *

def S1(pos, kind, ans, tail):
    def build(c, start):
        h = c.u("human", start, "go")
        a, b = [use("call-a")], [use("call-b", "TaskCreate")]
        srv = [suse("srv"), sres("srv", kind)]
        seq = {"first": [("s", srv), ("call-a", a), ("call-b", b)],
               "middle": [("call-a", a), ("s", srv), ("call-b", b)],
               "last": [("call-a", a), ("call-b", b), ("s", srv)],
               "inline_a": [("call-a", a + srv), ("call-b", b)],
               "inline_b": [("call-a", a), ("call-b", b + srv)],
               "splitrows": [("call-a", a), ("su", srv[:1]), ("sr", srv[1:]), ("call-b", b)]}[pos]
        p = h
        for uid, blocks in seq: p = c.a(uid, p, *blocks)
        ra = c.r("result-a", "call-a", "call-a")
        rb = c.r("result-b", "call-b", "call-b", task="17")
        tail_(c, {"ra": ra, "rb": rb, "last": p}[ans], tail)
    return build

def tail_(c, parent, tail):
    if tail == "answer":
        c.a("answer", parent, text("answer"), mid="m2")
    else:  # pending prompt followed by an image/meta note
        n = c.u("next", parent, "pending")
        c.meta("meta-note", n)

def S2(shape, ans, tail):
    def build(c, start):
        h = c.u("human", start, "go")
        a = c.a("call-a", h, use("call-a"))
        ra = c.r("result-a", a, "call-a")
        p = ra
        if shape == "text_between": p = c.a("mid-t", p, text("between"))
        if shape == "think_between": p = c.a("mid-k", p, think("between"))
        if shape == "server_between": p = c.a("mid-s", p, suse("srv"), sres("srv"))
        b = c.a("call-b", p, use("call-b", "TaskCreate"))
        rb = c.r("result-b", b, "call-b", task="17")
        last = rb
        if shape == "three":
            d = c.a("call-c", rb, use("call-c"))
            last = c.r("result-c", d, "call-c")
        tail_(c, {"ra": ra, "rb": rb, "last": last}[ans], tail)
    return build

def S3(shape, tail):
    def build(c, start):
        h = c.u("human", start, "go")
        a = c.a("call-a", h, use("call-a"))
        if shape in ("note_from_b", "server_from_b", "note_from_rb", "nextcall_after", "server_from_rb"):
            b = c.a("call-b", a, use("call-b", "TaskCreate"))
            ra = c.r("result-a", a, "call-a")
            rb = c.r("result-b", b, "call-b", task="17")
            if shape == "note_from_b": c.a("note", b, text("trail"))
            if shape == "server_from_b": c.a("note", b, suse("srv"), sres("srv"))
            if shape == "note_from_rb": c.a("note", rb, text("trail"))
            if shape == "server_from_rb": c.a("note", rb, suse("srv"), sres("srv"))
            if shape == "nextcall_after":
                d = c.a("call-c", b, use("call-c")); c.r("result-c", d, "call-c")
            tail_(c, ra, tail)
        elif shape == "receipt_a_after_b":
            b = c.a("call-b", a, use("call-b", "TaskCreate"))
            ra = c.r("result-a", a, "call-a")
            d = c.a("call-c", ra, use("call-c"))
            rc = c.r("result-c", d, "call-c")
            c.r("result-b", b, "call-b", task="17")
            tail_(c, rc, tail)
        elif shape == "receipt_a_after_b_from_b":
            b = c.a("call-b", a, use("call-b", "TaskCreate"))
            ra = c.r("result-a", a, "call-a")
            d = c.a("call-c", b, use("call-c"))
            c.r("result-b", b, "call-b", task="17")
            c.r("result-c", d, "call-c")
            tail_(c, ra, tail)
        elif shape == "call_after_receipt_note":
            ra = c.r("result-a", a, "call-a")
            b = c.a("call-b", ra, use("call-b", "TaskCreate"))
            n = c.a("note", b, text("trail"))
            c.r("result-b", b, "call-b", task="17")
            tail_(c, ra, tail)
        elif shape == "call_after_receipt_note_after_rb":
            ra = c.r("result-a", a, "call-a")
            b = c.a("call-b", ra, use("call-b", "TaskCreate"))
            rb = c.r("result-b", b, "call-b", task="17")
            c.a("note", b, text("trail"))
            tail_(c, ra, tail)
    return build

def S5(shape, create):
    """Chain call-a -> call-b -> narration, both receipts off-chain, then pending prompt + meta."""
    def build(c, start):
        h = c.u("human", start, "go")
        na, nb = ("TaskCreate" if create == "a" else "Read"), ("TaskCreate" if create == "b" else "Read")
        a = c.a("call-a", h, use("call-a", na))
        p = a
        if shape in ("narr_between", "narr_both"): p = c.a("mid-t", p, text("between"))
        if shape == "server_between": p = c.a("mid-s", p, suse("srv"), sres("srv"))
        b = c.a("call-b", p, use("call-b", nb))
        p = b
        if shape in ("narr_tail", "narr_both"): p = c.a("tail-t", p, text("tail"))
        if shape == "narr_tail2": p = c.a("tail-k", c.a("tail-t", p, text("tail")), think("tail2"))
        if shape == "server_tail": p = c.a("tail-s", p, suse("srv"), sres("srv"))
        c.r("result-a", a, "call-a", task="11" if create == "a" else None)
        c.r("result-b", b, "call-b", task="17" if create == "b" else None)
        tail_(c, p, "meta")
    return build

def variants(name, build):
    for compact, older in (("none", False), ("before", False), ("none", True), ("after", True)):
        c = Chat()
        start = pad(c)
        if compact == "before": start = c.compact("cb", start)
        build(c, start)
        if older:
            p = c.rows[-1]["uuid"]
            if compact == "after": p = c.compact("cb", p)
            q = c.u("later", p, "later"); c.a("later-t", q, text("later"), mid="m-later")
        yield "|".join((name, compact, "older" if older else "last")), c

def cases():
    defs = []
    for pos in ("first", "middle", "last", "inline_a", "inline_b", "splitrows"):
        for ans in ("ra", "rb"):
            for tail in ("answer", "meta"):
                defs.append((f"S1:{pos}:{ans}:{tail}", S1(pos, "web_search_tool_result", ans, tail)))
    defs.append(("S1:middle-servertoolresult:ra:answer", S1("middle", "server_tool_result", "ra", "answer")))
    defs.append(("S1:inline_b-servertoolresult:ra:meta", S1("inline_b", "server_tool_result", "ra", "meta")))
    for shape in ("plain", "text_between", "think_between", "server_between", "three"):
        for ans in ("ra", "rb") + (("last",) if shape == "three" else ()):
            for tail in ("answer", "meta"):
                defs.append((f"S2:{shape}:{ans}:{tail}", S2(shape, ans, tail)))
    for shape in ("note_from_b", "server_from_b", "note_from_rb", "server_from_rb", "nextcall_after",
                  "receipt_a_after_b", "receipt_a_after_b_from_b", "call_after_receipt_note", "call_after_receipt_note_after_rb"):
        for tail in ("answer", "meta"):
            defs.append((f"S3:{shape}:{tail}", S3(shape, tail)))
    for shape in ("plain", "narr_between", "narr_tail", "narr_tail2", "narr_both", "server_between", "server_tail"):
        for create in ("a", "b"):
            defs.append((f"S5:{shape}:task-{create}", S5(shape, create)))
    for name, build in defs:
        yield from variants(name, build)
