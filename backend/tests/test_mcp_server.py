import asyncio

from studygraph import mcp_server


def _call(name, args):
    async def run():
        return await mcp_server.mcp.call_tool(name, args)

    return asyncio.run(run())


def test_tools_are_listed():
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert {t.name for t in tools} == {"start_study_session", "review_study_session", "get_study_session"}


def test_tool_functions_round_trip():
    started = mcp_server.start_study_session("null hypothesis and p-value")
    assert started["status"] == "awaiting_review" and started["questions"]
    sid = started["session_id"]
    revised = mcp_server.review_study_session(sid, "revise", "harder", [started["questions"][0]["prompt"]])
    assert revised["revisions"] == 1
    assert mcp_server.review_study_session(sid, "approve")["status"] == "published"
    assert mcp_server.get_study_session(sid)["status"] == "published"


def test_call_through_mcp_protocol_layer():
    result = _call("start_study_session", {"goal": "conditional probability"})
    assert "awaiting_review" in str(result)
