from h import *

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

