import asyncio

from app.mcp_server import mcp


def test_mcp_tool_names_and_schemas():
    tools = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in tools}
    assert names == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }

    for tool in tools:
        assert tool.description and len(tool.description.strip()) >= 20
        assert tool.inputSchema["type"] == "object"
        assert tool.outputSchema
        properties = tool.inputSchema.get("properties", {})
        assert not {"user_id", "userid", "user", "email", "token", "auth", "authorization", "profile", "api_key"} & set(properties)
