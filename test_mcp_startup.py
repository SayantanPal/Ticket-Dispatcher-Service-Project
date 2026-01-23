#!/usr/bin/env python3
"""Quick test to verify MCP server can import and initialize."""
import sys
import os

# Set up environment
os.environ['PYTHONPATH'] = '/Users/i524773/Cline Hands-on Session/basic/Ticket_Dispatcher_Service_Proj1'
os.environ['API_BASE_URL'] = 'http://localhost:8000/api'

print("Testing MCP server import...")
try:
    from mcp_server import server
    print("✓ MCP server module imported successfully")
    print(f"✓ FastMCP app instance exists: {hasattr(server, 'app')}")
    if hasattr(server, 'app'):
        print(f"✓ App name: {server.app.name}")
    print("\nMCP server appears to be configured correctly!")
    sys.exit(0)
except Exception as e:
    print(f"✗ Error importing MCP server: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)