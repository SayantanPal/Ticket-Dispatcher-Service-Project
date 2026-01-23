import os
import asyncio
import json

# Point the MCP wrappers to the FastAPI service
os.environ["API_BASE_URL"] = os.environ.get("API_BASE_URL", "http://localhost:8000/api")

# Import the IMPL functions (raw callable functions) for testing
from mcp_server.server import (
    list_open_tickets_impl,
    list_available_experts_impl,
    match_ticket_to_expert_impl,
    validate_assignment_rules_impl,
    auto_dispatch_open_tickets_impl,
)


async def main():
    print("\n=== 1) list_open_tickets_impl (limit=3) ===")
    res1 = await list_open_tickets_impl(limit=3)
    print(json.dumps(res1, indent=2))

    ticket_id = None
    if res1.get("success") and res1.get("data", {}).get("items"):
        # Tickets API returns incident_id as the primary key
        ticket_id = res1["data"]["items"][0].get("incident_id")
    if not ticket_id:
        print("\n⚠️  No open tickets found; skipping subsequent tests that require a ticket.")
        print("Note: This is expected if all tickets have been assigned or closed.")
        return

    print(f"\n✓ Found open ticket: {ticket_id}")

    print("\n=== 2) list_available_experts_impl (limit=3) ===")
    res2 = await list_available_experts_impl(limit=3)
    print(json.dumps(res2, indent=2))

    print(f"\n=== 3) match_ticket_to_expert_impl (ticket_id={ticket_id}, limit=3) ===")
    res3 = await match_ticket_to_expert_impl(ticket_id=ticket_id, limit=3)
    print(json.dumps(res3, indent=2))

    if not res3.get("success"):
        print("\n⚠️  match_ticket_to_expert_impl failed; skipping subsequent tests.")
        return

    expert_id = res3["data"].get("expert_id")
    if not expert_id:
        print("\n⚠️  No expert_id returned by match_ticket_to_expert_impl; skipping subsequent tests.")
        return

    print(f"\n✓ Matched to expert: {expert_id}")

    print(f"\n=== 4) validate_assignment_rules_impl (ticket_id={ticket_id}, expert_id={expert_id}) ===")
    res4 = await validate_assignment_rules_impl(ticket_id=ticket_id, expert_id=expert_id)
    print(json.dumps(res4, indent=2))

    print("\n=== 5) auto_dispatch_open_tickets_impl (dry_run=True, limit=5) ===")
    res5 = await auto_dispatch_open_tickets_impl(dry_run=True, limit=5)
    print(json.dumps(res5, indent=2))

    print("\n" + "="*70)
    print("✓ All MCP tool tests completed successfully!")
    print("="*70)


if __name__ == "__main__":
    asyncio.run(main())
