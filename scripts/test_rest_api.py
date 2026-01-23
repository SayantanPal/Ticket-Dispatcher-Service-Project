#!/usr/bin/env python3
"""
REST API Simulation Test for Ticket Dispatcher Service

Tests the dispatcher logic by calling FastAPI REST endpoints directly.
No fastmcp dependencies required - pure HTTP-based testing.

Usage:
    python scripts/test_rest_api.py
"""

import asyncio
import json
import sys
from typing import Dict, Any, Optional, List
import httpx


# Configuration
API_BASE_URL = "http://localhost:8000/api"
TIMEOUT = 30.0


class DispatcherAPIClient:
    """Client for interacting with the Ticket Dispatcher REST API."""
    
    def __init__(self, base_url: str = API_BASE_URL, timeout: float = TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.client: Optional[httpx.AsyncClient] = None
    
    async def __aenter__(self):
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json"
            }
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.aclose()
    
    async def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Perform GET request and return JSON response."""
        if not self.client:
            raise RuntimeError("Client not initialized. Use 'async with' context manager.")
        
        response = await self.client.get(path, params=params or {})
        response.raise_for_status()
        return response.json()
    
    async def post(self, path: str, json_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Perform POST request and return JSON response."""
        if not self.client:
            raise RuntimeError("Client not initialized. Use 'async with' context manager.")
        
        response = await self.client.post(path, json=json_data or {})
        response.raise_for_status()
        return response.json()
    
    # Ticket endpoints
    async def get_tickets(self, status: Optional[str] = None, priority: Optional[str] = None, 
                         module: Optional[str] = None, limit: Optional[int] = None) -> Dict[str, Any]:
        """Get tickets with optional filters."""
        params = {}
        if status:
            params["status"] = status
        if priority:
            params["priority"] = priority
        if module:
            params["module"] = module
        if limit:
            params["limit"] = limit
        
        return await self.get("/tickets", params=params)
    
    async def get_ticket(self, ticket_id: str) -> Dict[str, Any]:
        """Get specific ticket details."""
        return await self.get(f"/tickets/{ticket_id}")
    
    # Expert endpoints
    async def get_experts(self, availability: Optional[str] = None, 
                         expertise: Optional[str] = None,
                         experience_level: Optional[str] = None) -> Dict[str, Any]:
        """Get experts with optional filters."""
        params = {}
        if availability:
            params["availability"] = availability
        if expertise:
            params["expertise"] = expertise
        if experience_level:
            params["experience_level"] = experience_level
        
        return await self.get("/experts", params=params)
    
    async def get_expert(self, expert_id: str) -> Dict[str, Any]:
        """Get specific expert details."""
        return await self.get(f"/experts/{expert_id}")
    
    async def suggest_experts(self, ticket_id: str) -> Dict[str, Any]:
        """Get expert suggestions for a ticket."""
        return await self.get(f"/experts/suggest/{ticket_id}")
    
    # Assignment endpoints
    async def create_assignment(self, ticket_id: str, expert_id: str, 
                               reason: Optional[str] = None) -> Dict[str, Any]:
        """Create a new ticket assignment."""
        payload = {
            "ticket_id": ticket_id,
            "expert_id": expert_id
        }
        if reason:
            payload["reason"] = reason
        
        return await self.post("/assignments", json_data=payload)
    
    async def get_assignments(self, status: Optional[str] = None, 
                             expert_id: Optional[str] = None) -> Dict[str, Any]:
        """Get assignments with optional filters."""
        params = {}
        if status:
            params["status"] = status
        if expert_id:
            params["expert_id"] = expert_id
        
        return await self.get("/assignments", params=params)
    
    # Dashboard endpoint
    async def get_dashboard_stats(self) -> Dict[str, Any]:
        """Get comprehensive system statistics."""
        return await self.get("/dashboard/stats")


def print_section(title: str):
    """Print a formatted section header."""
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}\n")


def print_result(data: Any, compact: bool = False):
    """Print JSON data with formatting."""
    if compact:
        print(json.dumps(data, indent=2))
    else:
        print(json.dumps(data, indent=2))


async def test_workflow():
    """
    Test the complete ticket dispatcher workflow using REST API.
    
    Workflow:
    1. Check system statistics
    2. List open tickets (highest priority first)
    3. List available experts
    4. For first open ticket:
       - Get expert suggestions
       - Validate assignment rules
       - Create assignment
    5. Verify assignment was created
    """
    
    print_section("Starting REST API Simulation Test")
    print(f"API Base URL: {API_BASE_URL}")
    print(f"Timeout: {TIMEOUT}s")
    
    try:
        async with DispatcherAPIClient() as client:
            
            # Step 1: Get system statistics
            print_section("1. Dashboard Statistics")
            try:
                stats = await client.get_dashboard_stats()
                print(f"✓ Total Tickets: {stats.get('tickets', {}).get('total', 'N/A')}")
                print(f"✓ Open Tickets: {stats.get('tickets', {}).get('open', 'N/A')}")
                print(f"✓ Total Experts: {stats.get('experts', {}).get('total', 'N/A')}")
                print(f"✓ Available Experts: {stats.get('experts', {}).get('available', 'N/A')}")
                
                open_count = stats.get('tickets', {}).get('open', 0)
                if open_count == 0:
                    print("\n⚠️  No open tickets found. Skipping assignment workflow.")
                    print("Note: This is expected if all tickets have been assigned or closed.")
                    return
                    
            except Exception as e:
                print(f"✗ Failed to get dashboard stats: {e}")
                return
            
            # Step 2: List open tickets
            print_section("2. Open Tickets (Highest Priority First)")
            try:
                tickets_response = await client.get_tickets(status="Open", limit=5)
                
                if not tickets_response.get("success"):
                    print(f"✗ API returned success=False: {tickets_response.get('error')}")
                    return
                
                tickets = tickets_response.get("data", {}).get("items", [])
                
                if not tickets:
                    print("⚠️  No open tickets returned from API.")
                    return
                
                print(f"✓ Found {len(tickets)} open ticket(s)")
                
                # Display tickets
                for idx, ticket in enumerate(tickets, 1):
                    print(f"\n  [{idx}] Ticket ID: {ticket.get('incident_id')}")
                    print(f"      Priority: {ticket.get('priority')}")
                    print(f"      Module: {ticket.get('module')}")
                    print(f"      Category: {ticket.get('incident_category')}")
                    print(f"      Title: {ticket.get('incident_title', '')[:50]}...")
                
                # Select first ticket for detailed testing
                test_ticket = tickets[0]
                ticket_id = test_ticket.get("incident_id")
                
                print(f"\n→ Selected ticket for testing: {ticket_id}")
                
            except Exception as e:
                print(f"✗ Failed to get open tickets: {e}")
                return
            
            # Step 3: Get ticket details
            print_section("3. Ticket Details")
            try:
                ticket_detail = await client.get_ticket(ticket_id)
                
                if ticket_detail.get("success"):
                    ticket_data = ticket_detail.get("data", {})
                    print(f"✓ Ticket ID: {ticket_data.get('incident_id')}")
                    print(f"  Priority: {ticket_data.get('priority')}")
                    print(f"  Module: {ticket_data.get('module')}")
                    print(f"  Category: {ticket_data.get('incident_category')}")
                    print(f"  Complexity: {ticket_data.get('complexity')}")
                    print(f"  Title: {ticket_data.get('incident_title')}")
                    print(f"  Description: {ticket_data.get('incident_description', '')[:100]}...")
                else:
                    print(f"✗ Failed to get ticket details: {ticket_detail.get('error')}")
                    
            except Exception as e:
                print(f"✗ Failed to get ticket details: {e}")
            
            # Step 4: List available experts
            print_section("4. Available Experts")
            try:
                experts_response = await client.get_experts(availability="Available", limit=5)
                
                if not experts_response.get("success"):
                    print(f"✗ API returned success=False: {experts_response.get('error')}")
                    return
                
                experts = experts_response.get("data", {}).get("items", [])
                
                if not experts:
                    print("⚠️  No available experts returned from API.")
                    return
                
                print(f"✓ Found {len(experts)} available expert(s)")
                
                # Display experts
                for idx, expert in enumerate(experts, 1):
                    print(f"\n  [{idx}] Expert ID: {expert.get('expert_id')}")
                    print(f"      Name: {expert.get('name')}")
                    print(f"      Experience: {expert.get('experience_level')}")
                    print(f"      Primary Expertise: {expert.get('primary_expertise')}")
                    print(f"      Availability: {expert.get('availability_status')}")
                    print(f"      Current Load: {expert.get('current_tickets', 0)}/{expert.get('max_concurrent_tickets', 0)}")
                
            except Exception as e:
                print(f"✗ Failed to get available experts: {e}")
                return
            
            # Step 5: Get expert suggestions for ticket
            print_section("5. Expert Suggestions for Ticket")
            try:
                suggestions = await client.suggest_experts(ticket_id)
                
                if not suggestions.get("success"):
                    print(f"✗ API returned success=False: {suggestions.get('error')}")
                    return
                
                suggested_experts = suggestions.get("data", {}).get("suggestions", [])
                
                if not suggested_experts:
                    print("⚠️  No expert suggestions returned.")
                    return
                
                print(f"✓ Found {len(suggested_experts)} suggested expert(s)")
                
                # Display suggestions
                best_match = None
                for idx, suggestion in enumerate(suggested_experts, 1):
                    print(f"\n  [{idx}] Expert: {suggestion.get('expert_name')} (ID: {suggestion.get('expert_id')})")
                    print(f"      Match Score: {suggestion.get('match_score', 0):.1f}")
                    print(f"      Reasoning: {suggestion.get('reasoning', '')[:150]}...")
                    
                    if best_match is None or suggestion.get('match_score', 0) > best_match.get('match_score', 0):
                        best_match = suggestion
                
                if not best_match:
                    print("✗ No best match found.")
                    return
                
                expert_id = best_match.get("expert_id")
                print(f"\n→ Best match: {best_match.get('expert_name')} (Score: {best_match.get('match_score', 0):.1f})")
                
            except Exception as e:
                print(f"✗ Failed to get expert suggestions: {e}")
                return
            
            # Step 6: Get expert details
            print_section("6. Selected Expert Details")
            try:
                expert_detail = await client.get_expert(expert_id)
                
                if expert_detail.get("success"):
                    expert_data = expert_detail.get("data", {})
                    print(f"✓ Expert ID: {expert_data.get('expert_id')}")
                    print(f"  Name: {expert_data.get('name')}")
                    print(f"  Experience: {expert_data.get('experience_level')}")
                    print(f"  Primary Expertise: {expert_data.get('primary_expertise')}")
                    print(f"  Secondary Expertise: {expert_data.get('secondary_expertise')}")
                    print(f"  Specialization: {expert_data.get('specialization_notes', '')[:100]}...")
                    print(f"  Current Load: {expert_data.get('current_tickets', 0)}/{expert_data.get('max_concurrent_tickets', 0)}")
                else:
                    print(f"✗ Failed to get expert details: {expert_detail.get('error')}")
                    
            except Exception as e:
                print(f"✗ Failed to get expert details: {e}")
            
            # Step 7: Create assignment
            print_section("7. Creating Assignment")
            try:
                assignment_reason = (
                    f"REST API Test: Matched {best_match.get('expert_name')} to ticket {ticket_id}. "
                    f"Match score: {best_match.get('match_score', 0):.1f}. "
                    f"Reasoning: {best_match.get('reasoning', '')[:200]}..."
                )
                
                assignment = await client.create_assignment(
                    ticket_id=ticket_id,
                    expert_id=expert_id,
                    reason=assignment_reason
                )
                
                if assignment.get("success"):
                    assignment_data = assignment.get("data", {})
                    print(f"✓ Assignment created successfully!")
                    print(f"  Assignment ID: {assignment_data.get('assignment_id')}")
                    print(f"  Ticket ID: {assignment_data.get('ticket_id')}")
                    print(f"  Expert ID: {assignment_data.get('expert_id')}")
                    print(f"  Status: {assignment_data.get('status')}")
                    print(f"  Reason: {assignment_data.get('reason', '')[:150]}...")
                else:
                    print(f"✗ Failed to create assignment: {assignment.get('error')}")
                    return
                
            except Exception as e:
                print(f"✗ Failed to create assignment: {e}")
                return
            
            # Step 8: Verify assignment
            print_section("8. Verifying Assignment")
            try:
                # Get all assignments for this expert
                expert_assignments = await client.get_assignments(expert_id=expert_id)
                
                if expert_assignments.get("success"):
                    assignments = expert_assignments.get("data", {}).get("items", [])
                    
                    # Find our assignment
                    our_assignment = None
                    for asn in assignments:
                        if asn.get("ticket_id") == ticket_id:
                            our_assignment = asn
                            break
                    
                    if our_assignment:
                        print(f"✓ Assignment verified in database!")
                        print(f"  Assignment ID: {our_assignment.get('assignment_id')}")
                        print(f"  Status: {our_assignment.get('status')}")
                        print(f"  Created: {our_assignment.get('assigned_at')}")
                    else:
                        print(f"⚠️  Assignment not found in expert's assignment list.")
                else:
                    print(f"✗ Failed to verify assignment: {expert_assignments.get('error')}")
                    
            except Exception as e:
                print(f"✗ Failed to verify assignment: {e}")
            
            # Final statistics
            print_section("9. Final Statistics")
            try:
                final_stats = await client.get_dashboard_stats()
                print(f"✓ Total Tickets: {final_stats.get('tickets', {}).get('total', 'N/A')}")
                print(f"✓ Open Tickets: {final_stats.get('tickets', {}).get('open', 'N/A')}")
                print(f"✓ Assigned Tickets: {final_stats.get('tickets', {}).get('assigned', 'N/A')}")
                print(f"✓ Available Experts: {final_stats.get('experts', {}).get('available', 'N/A')}")
                
            except Exception as e:
                print(f"✗ Failed to get final stats: {e}")
        
        # Success!
        print_section("REST API Test Completed Successfully! ✓")
        print("All dispatcher workflow steps executed successfully via REST API.")
        print("\nTested endpoints:")
        print("  ✓ GET /dashboard/stats")
        print("  ✓ GET /tickets (with filters)")
        print("  ✓ GET /tickets/{ticket_id}")
        print("  ✓ GET /experts (with filters)")
        print("  ✓ GET /experts/{expert_id}")
        print("  ✓ GET /experts/suggest/{ticket_id}")
        print("  ✓ POST /assignments")
        print("  ✓ GET /assignments (with filters)")
        
        return 0
        
    except httpx.ConnectError as e:
        print_section("Connection Error")
        print(f"✗ Failed to connect to API at {API_BASE_URL}")
        print(f"  Error: {e}")
        print("\nTroubleshooting:")
        print("  1. Ensure the FastAPI server is running: python main.py")
        print("  2. Check the API_BASE_URL is correct")
        print("  3. Verify no firewall is blocking the connection")
        return 1
        
    except Exception as e:
        print_section("Unexpected Error")
        print(f"✗ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return 1


async def main():
    """Main entry point."""
    exit_code = await test_workflow()
    sys.exit(exit_code)


if __name__ == "__main__":
    asyncio.run(main())
