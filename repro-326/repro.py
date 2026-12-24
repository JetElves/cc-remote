"""Minimal reproductions. usage: PYTHONPATH=<tree>:. python repro.py turn-rows|turn-text|turn-mcp-img|batch|plan|team"""
import asyncio, json, os, sys, uuid
import h
from h import *
import s_rest

def turn_rows():
    """One turn of 2100 tool calls (~4200 records, far below 8 MiB), then an ordinary turn."""
    return s_rest.giant("rows2100", True, False)
def turn_text():
    """One turn with 4 x 9 MiB tool results (36 MiB, file under the 64 MiB source limit)."""
    return s_rest.giant("text36", True, False)
def turn_mcp_img():
    """One turn with 40 x 900 KB screenshots returned by a non-Read tool."""
    return s_rest.giant("img_mcp36", True, False)
def batch():
    """One API message with 600 parallel calls (>1024 rows)."""
    return s_rest.wide(600)
def plan_():
    """1800 TodoWrite snapshots, about 3 KB each (cumulative plan input above 4 MiB)."""
    return s_rest.plans(1800, 3000)
def team_():
    """call-a -> teammate row -> call-b; both receipts, answer continues from result-a."""
    return s_rest.S7team("between_blocks")

def rewrite():
    """Two ordinary turns over 8 MiB; then the first prompt row is appended again, byte for byte."""
    import rw_shapes
    c, start = rw_shapes.shape("linear", False)
    c.append = [c.rows[start]]
    return c

async def main(name):
    chat = {"turn-rows": turn_rows, "turn-text": turn_text, "turn-mcp-img": turn_mcp_img,
            "batch": batch, "plan": plan_, "team": team_, "rewrite": rewrite}[name]()
    sid = str(uuid.uuid4()); path = h.write(sid, chat.rows)
    h.write(sid, getattr(chat, "append", []), append=True)
    print("tree", h.stream.__file__.split("/cc_remote/")[0], "bytes", os.path.getsize(path), "records", len(chat.rows))
    turns, errors = await h.browse(sid, 4)
    blob = h.dump(turns)
    print("turns", [t.prompt for t, _ in turns], "errors", errors[:2])
    print("missing", [m for m in chat.expect if m not in blob][:8])
    if chat.tasks:
        got = await h.plan(sid)
        print("plan", got.get("error") or f"{len(got['tasks'])} tasks")

asyncio.run(main(sys.argv[1]))
