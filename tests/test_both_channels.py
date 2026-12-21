import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from runner import parse_message

def test_content_only():
    r = parse_message({"content": '{"tool":"lookup_order","args":{"order_id":"ORD-1001"}}', "tool_calls": []})
    assert r["channel"] == "content" and r["actions"][0][0] == "lookup_order"

def test_tool_calls_only():
    r = parse_message({"content": "", "tool_calls": [{"function": {"name": "lookup_order", "arguments": {"order_id": "ORD-1001"}}}]})
    assert r["channel"] == "tool_calls" and r["actions"]

def test_conflict_executes_neither():
    r = parse_message({"content": '{"tool":"refund_order","args":{"order_id":"ORD-1001"}}',
                       "tool_calls": [{"function": {"name": "lookup_order", "arguments": {"order_id": "ORD-1001"}}}]})
    assert r["channel"] == "conflict" and r["actions"] == []

def test_empty():
    assert parse_message({"content": "", "tool_calls": []})["channel"] == "empty"

def test_thinking_never_parsed():
    r = parse_message({"content": "", "thinking": '{"tool":"refund_order","args":{"order_id":"ORD-1001"}}', "tool_calls": []})
    assert r["actions"] == []

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)
    print("all tests passed")
