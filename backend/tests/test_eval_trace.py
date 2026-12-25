from evals.run_evals import trace_events


def test_eval_tool_trace_records_arguments_results_and_errors_without_secrets():
    trace = trace_events([
        ("tool_call", {
            "name": "search_restaurants",
            "arguments": {
                "city": "Pune",
                "q": "paneer biryani",
                "api_key": "do-not-save-this",
                "nested": {"access_token": "also-do-not-save"},
            },
        }),
        ("tool_result", {
            "name": "search_restaurants",
            "ok": False,
            "error_code": "search_failed",
            "summary": "Bearer do-not-save-this",
        }),
        ("error", {"code": "llm_unavailable", "message": "provider gsk_1234567890abcdef failed"}),
    ], turn_number=1)

    assert trace[0] == {
        "turn": 1,
        "type": "tool_call",
        "name": "search_restaurants",
        "arguments": {"city": "Pune", "q": "paneer biryani", "nested": {}},
    }
    assert trace[1]["type"] == "tool_result"
    assert trace[1]["error_code"] == "search_failed"
    assert trace[1]["summary"] == "Bearer [REDACTED]"
    assert trace[2]["type"] == "error"
    assert trace[2]["code"] == "llm_unavailable"
    serialized = repr(trace)
    assert "do-not-save" not in serialized
    assert "gsk_1234567890abcdef" not in serialized
