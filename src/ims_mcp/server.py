"""MCP Server for Israeli Meteorological Service weather data."""

import asyncio
import json
import logging
from typing import Any, Dict, List

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from mcp.server import Server
from mcp.types import (
    CallToolResult,
    ReadResourceResult,
    Resource,
    TextContent,
    TextResourceContents,
    Tool,
)
from pydantic import BaseModel, Field

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ims-mcp-server")

# Base URL for IMS API
IMS_BASE_URL = "https://ims.gov.il"


class IMSClient:
    """Client for interacting with IMS API."""

    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30.0)

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()

    async def get_data(self, path: str) -> Dict[str, Any]:
        """Fetch data from IMS API."""
        url = f"{IMS_BASE_URL}{path}"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            response_json = response.json()
            return response_json.get("data", {})
        except httpx.HTTPError as e:
            logger.error(f"HTTP error fetching {url}: {e}")
            raise
        except Exception as e:
            logger.error(f"Error fetching {url}: {e}")
            raise


class IMSToolParams(BaseModel):
    """Base parameters for IMS tools."""

    language: str = Field(
        default="he", description="Language code (he for Hebrew, en for English)"
    )


class ForecastDataParams(IMSToolParams):
    """Parameters for forecast data tool."""

    location_id: int = Field(description="Location ID from locations_info")


class IMSAlertsParams(IMSToolParams):
    """Parameters for IMS alerts tool."""

    pass


class WeatherAnalysisParams(IMSToolParams):
    """Parameters for weather analysis tool."""

    location_id: int = Field(description="Location ID for current weather analysis")


class CityPortalParams(IMSToolParams):
    """Parameters for city portal tool."""

    location_id: int = Field(description="Location ID for full location information")


# Initialize the server
server = Server("ims-mcp-server")
ims_client = IMSClient()


@server.list_resources()
async def handle_list_resources() -> List[Resource]:
    """List available IMS resources."""
    return [
        Resource(
            uri="ims://locations/he",
            name="Weather Locations (Hebrew)",
            description="List of weather monitoring locations (cities) in Israel (Hebrew)",
            mimeType="application/json",
        ),
        Resource(
            uri="ims://locations/en",
            name="Weather Locations (English)",
            description="List of weather monitoring locations (cities) in Israel (English)",
            mimeType="application/json",
        ),
        Resource(
            uri="ims://wind-directions/he",
            name="Wind Direction Codes (Hebrew)",
            description="Wind direction codes and their azimuth mappings (Hebrew)",
            mimeType="application/json",
        ),
        Resource(
            uri="ims://wind-directions/en",
            name="Wind Direction Codes (English)",
            description="Wind direction codes and their azimuth mappings (English)",
            mimeType="application/json",
        ),
        Resource(
            uri="ims://weather-codes/he",
            name="Weather Condition Codes (Hebrew)",
            description="Weather condition codes and their descriptions (Hebrew)",
            mimeType="application/json",
        ),
        Resource(
            uri="ims://weather-codes/en",
            name="Weather Condition Codes (English)",
            description="Weather condition codes and their descriptions (English)",
            mimeType="application/json",
        ),
    ]


@server.read_resource()
async def handle_read_resource(uri: str) -> ReadResourceResult:
    """Read IMS resource data."""
    try:
        if uri.startswith("ims://locations/"):
            language = uri.split("/")[-1]
            data = await ims_client.get_data(f"/{language}/locations_info")
            return ReadResourceResult(
                contents=[
                    TextResourceContents(
                        uri=uri + "/" + location.get("lid", "unknown"),
                        mimeType="application/json",
                        text=json.dumps(location, ensure_ascii=False),
                    )
                    for key, location in data.items()
                ]
            )

        elif uri.startswith("ims://wind-directions/"):
            language = uri.split("/")[-1]
            data = await ims_client.get_data(f"/{language}/wind_directions")
            return ReadResourceResult(
                contents=[
                    TextResourceContents(
                        uri=uri + "/" + wind_direction.get("direction", "unknown"),
                        mimeType="application/json",
                        text=json.dumps(wind_direction, ensure_ascii=False),
                    )
                    for key, wind_direction in data.items()
                ]
            )

        elif uri.startswith("ims://weather-codes/"):
            language = uri.split("/")[-1]
            data = await ims_client.get_data(f"/{language}/weather_codes")
            return ReadResourceResult(
                contents=[
                    TextResourceContents(
                        uri=uri + "/" + weather_code.get("weather_code", "unknown"),
                        mimeType="application/json",
                        text=json.dumps(weather_code, ensure_ascii=False),
                    )
                    for key, weather_code in data.items()
                ]
            )

        else:
            raise ValueError(f"Unknown resource URI: {uri}")

    except Exception as e:
        logger.error(f"Error reading resource {uri}: {e}")
        raise ValueError(f"Failed to read resource: {str(e)}")


@server.list_tools()
async def handle_list_tools() -> List[Tool]:
    """List available IMS tools."""
    return [
        Tool(
            name="get_forecast_data",
            description="Get weather forecast data for a specific location (based on ims://locations location_id), by language: 'he'(Hebrew), 'en'(English)",
            inputSchema=ForecastDataParams.model_json_schema(),
        ),
        Tool(
            name="get_ims_alerts",
            description="Get current weather alerts from IMS, by language: 'he'(Hebrew), 'en'(English)",
            inputSchema=IMSAlertsParams.model_json_schema(),
        ),
        Tool(
            name="get_weather_analysis",
            description="Get current weather analysis for a specific location (based on ims://locations location_id), by language: 'he'(Hebrew), 'en'(English)",
            inputSchema=WeatherAnalysisParams.model_json_schema(),
        ),
        Tool(
            name="get_city_portal",
            description="Get comprehensive location information including weather data (based on ims://locations location_id), by language: 'he'(Hebrew), 'en'(English)",
            inputSchema=CityPortalParams.model_json_schema(),
        ),
    ]


@server.call_tool()
async def handle_call_tool(name: str, arguments: Dict[str, Any]) -> CallToolResult:
    """Handle tool calls."""
    try:
        if name == "get_forecast_data":
            params = ForecastDataParams(**arguments)
            data = await ims_client.get_data(
                f"/{params.language}/forecast_data/{params.location_id}"
            )
            return CallToolResult(
                content=[
                    TextContent(type="text", text=json.dumps(data, ensure_ascii=False))
                ]
            )

        elif name == "get_ims_alerts":
            params = IMSAlertsParams(**arguments)
            data = await ims_client.get_data(f"/{params.language}/ims_alerts")
            return CallToolResult(
                content=[
                    TextContent(type="text", text=json.dumps(data, ensure_ascii=False))
                ]
            )

        elif name == "get_weather_analysis":
            params = WeatherAnalysisParams(**arguments)
            data = await ims_client.get_data(
                f"/{params.language}/now_analysis/{params.location_id}"
            )
            return CallToolResult(
                content=[
                    TextContent(type="text", text=json.dumps(data, ensure_ascii=False))
                ]
            )

        elif name == "get_city_portal":
            params = CityPortalParams(**arguments)
            data = await ims_client.get_data(
                f"/{params.language}/city_portal/{params.location_id}"
            )
            return CallToolResult(
                content=[
                    TextContent(type="text", text=json.dumps(data, ensure_ascii=False))
                ]
            )

        else:
            raise ValueError(f"Unknown tool: {name}")

    except Exception as e:
        logger.error(f"Error in {name}: {e}")
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: {str(e)}")]
        )


# Create FastAPI app
app = FastAPI(title="IMS MCP Server", version="0.1.0")


@app.post("/")
async def handle_mcp_request(request: Request):
    """Handle MCP requests via StreamableHttp."""
    try:
        # Validate Origin header for security
        origin = request.headers.get("origin")
        if (
            origin
            and not origin.startswith("http://localhost")
            and not origin.startswith("https://localhost")
        ):
            logger.warning(f"Rejecting connection from origin: {origin}")
            raise HTTPException(status_code=403, detail="Invalid origin")

        message = await request.json()
        logger.info(f"Received MCP message: {message.get('method', 'unknown')}")

        # Process the MCP message
        if message.get("method") == "initialize":
            response = {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "ims-mcp-server", "version": "0.1.0"},
                },
            }
        elif message.get("method") == "resources/list":
            resources = await handle_list_resources()
            resources_data = []
            for resource in resources:
                resource_dict = resource.model_dump(exclude_none=True, mode="json")
                # Ensure URI is a string
                if "uri" in resource_dict and hasattr(resource_dict["uri"], "__str__"):
                    resource_dict["uri"] = str(resource_dict["uri"])
                resources_data.append(resource_dict)

            response = {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "result": {"resources": resources_data},
            }
        elif message.get("method") == "resources/read":
            params = message.get("params", {})
            uri = params.get("uri")
            if not uri:
                raise ValueError("Missing required parameter: uri")

            result = await handle_read_resource(uri)
            result_dict = result.model_dump(mode="json")

            # Ensure all URI fields are strings
            if "contents" in result_dict:
                for content in result_dict["contents"]:
                    if "uri" in content and hasattr(content["uri"], "__str__"):
                        content["uri"] = str(content["uri"])

            response = {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "result": result_dict,
            }
        elif message.get("method") == "tools/list":
            tools = await handle_list_tools()
            # Filter out null values to match MCP inspector expectations
            tools_data = []
            for tool in tools:
                tool_dict = tool.model_dump(exclude_none=True)
                # Ensure required fields are present
                if "title" not in tool_dict:
                    tool_dict["title"] = tool_dict["name"]
                tools_data.append(tool_dict)

            response = {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "result": {"tools": tools_data},
            }
        elif message.get("method") == "tools/call":
            params = message.get("params", {})
            tool_name = params.get("name")
            arguments = params.get("arguments", {})
            result = await handle_call_tool(tool_name, arguments)
            response = {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "result": result.model_dump(),
            }
        elif message.get("method") == "ping":
            response = {"jsonrpc": "2.0", "id": message.get("id"), "result": {}}
        else:
            response = {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {message.get('method')}",
                },
            }

        return JSONResponse(content=response)

    except Exception as e:
        logger.error(f"Error handling MCP request: {e}")
        return JSONResponse(
            content={
                "jsonrpc": "2.0",
                "id": message.get("id") if "message" in locals() else None,
                "error": {"code": -32603, "message": str(e)},
            },
            status_code=500,
        )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "server": "ims-mcp-server", "version": "0.1.0"}


@app.get("/info")
async def server_info():
    """Server information endpoint."""
    return {
        "name": "ims-mcp-server",
        "version": "0.1.0",
        "description": "MCP Server for Israeli Meteorological Service weather data",
        "transport": "StreamableHttp",
        "endpoints": {"mcp": "/", "health": "/health", "info": "/info"},
    }


async def main():
    """Run the server using StreamableHttp transport."""
    config = uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="info")
    server_instance = uvicorn.Server(config)
    await server_instance.serve()


if __name__ == "__main__":
    asyncio.run(main())
