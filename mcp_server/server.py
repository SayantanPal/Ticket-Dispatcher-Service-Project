import os
import asyncio
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

# FastMCP server library (Python)
from fastmcp import FastMCP

from mcp_server.utils.http import (
    build_client,
    api_get,
    api_post,
    envelope_success,
    envelope_error,
)

# Enums and rubric mapping aligned with backend schemas
PRIORITIES = ["Critical", "High", "Medium", "Low"]
EXPERIENCE_LEVELS = ["Senior", "Mid-Level", "Junior"]
TICKET_STATUSES = ["Open", "In Progress", "Resolved", "Closed"]


def experience_satisfies_complexity(experience_level: str, complexity: Optional[str]) -> bool:
    """
    Rule 7: Always assign more complex tickets to higher experienced experts.
    - High complexity -> Senior only
    - Medium complexity -> Mid-Level or Senior
    - Low complexity -> Junior/Mid-Level/Senior
    """
    if not complexity:
        return True
    if complexity == "High":
        return experience_level == "Senior"
    if complexity == "Medium":
        return experience_level in ("Mid-Level", "Senior")
    if complexity == "Low":
        return experience_level in ("Junior", "Mid-Level", "Senior")
    return True


def parse_reason_flags(match_reason: str) -> Tuple[bool, bool, bool]:
    """
    Infer primary/secondary/specialization matches from match_reason text produced by MatchingService.
    """
    reason_lower = match_reason.lower()
    primary = "primary expertise" in reason_lower
    secondary = "secondary skills" in reason_lower
    specialization = "specialization" in reason_lower
    return primary, secondary, specialization


# ============================================================================
# CORE LOGIC FUNCTIONS (callable as regular Python functions for testing)
# ============================================================================

async def list_open_tickets_impl(
    priority: Optional[str] = None,
    module: Optional[str] = None,
    limit: int = 50
) -> Dict[str, Any]:
    """
    Fetch open tickets, optionally filtered by single priority or module, with pagination aggregation.
    """
    sources = []

    async with build_client() as client:
        collected: List[Dict[str, Any]] = []
        page = 1
        page_size = min(limit, 100)
        while len(collected) < limit:
            params: Dict[str, Any] = {
                "page": page,
                "page_size": page_size,
                "status": "Open",
            }
            if priority:
                params["priority"] = priority
            if module:
                params["module"] = module

            resp = await api_get(client, "/tickets", params=params)
            sources.append(f"GET /tickets?{params}")
            if resp.status_code != 200:
                return envelope_error(
                    "API_ERROR",
                    f"Tickets API returned {resp.status_code}",
                    sources=sources,
                )
            data = resp.json()
            items = data.get("items", [])
            collected.extend(items)
            total_pages = data.get("total_pages") or 1
            page += 1
            if page > total_pages:
                break

        result = {
            "items": collected[:limit],
            "page_info": {
                "total": len(collected),
                "next_cursor": None,
            },
        }
        return envelope_success(result, sources=sources)


async def list_available_experts_impl(
    primary_expertise: Optional[str] = None,
    limit: int = 50
) -> Dict[str, Any]:
    """
    Fetch experts with availability_status=Available, optional primary_expertise filter.
    """
    sources = []

    async with build_client() as client:
        collected: List[Dict[str, Any]] = []
        page = 1
        page_size = min(limit, 100)
        while len(collected) < limit:
            params: Dict[str, Any] = {
                "page": page,
                "page_size": page_size,
                "availability_status": "Available",
            }
            if primary_expertise:
                params["primary_expertise"] = primary_expertise

            resp = await api_get(client, "/experts", params=params)
            sources.append(f"GET /experts?{params}")
            if resp.status_code != 200:
                return envelope_error(
                    "API_ERROR",
                    f"Experts API returned {resp.status_code}",
                    sources=sources,
                )
            data = resp.json()
            items = data.get("items", [])
            collected.extend(items)
            total_pages = data.get("total_pages") or 1
            page += 1
            if page > total_pages:
                break

        result = {
            "items": collected[:limit],
            "page_info": {
                "total": len(collected),
                "next_cursor": None,
            },
        }
        return envelope_success(result, sources=sources)


async def match_ticket_to_expert_impl(
    ticket_id: str,
    strategy: str = "balanced",
    limit: int = 5
) -> Dict[str, Any]:
    """
    Compute best expert for a ticket using backend suggestion service + rule checks.
    """
    sources = []

    async with build_client() as client:
        # Fetch ticket details
        t_resp = await api_get(client, f"/tickets/{ticket_id}")
        sources.append(f"GET /tickets/{ticket_id}")
        if t_resp.status_code != 200:
            return envelope_error(
                "NOT_FOUND",
                f"Ticket {ticket_id} not found",
                sources=sources,
            )
        ticket = t_resp.json()
        if ticket.get("status") != "Open":
            return envelope_error(
                "RULE_VIOLATION",
                "Ticket must be Open for matching",
                violations=[{"rule": "open_only", "detail": f"status={ticket.get('status')}"}],
                sources=sources,
            )

        # Fetch suggestions
        s_resp = await api_get(client, f"/tickets/{ticket_id}/suggest-experts", params={"limit": limit})
        sources.append(f"GET /tickets/{ticket_id}/suggest-experts?limit={limit}")
        if s_resp.status_code != 200:
            return envelope_error(
                "API_ERROR",
                f"Suggest experts API returned {s_resp.status_code}",
                sources=sources,
            )
        suggestions = s_resp.json()
        if not suggestions:
            return envelope_error(
                "NO_MATCH",
                "No expert suggestions available",
                sources=sources,
            )

        best = suggestions[0]
        primary_match, secondary_match, specialization_match = parse_reason_flags(best.get("match_reason", ""))

        checks = {
            "availability": best.get("availability_status") == "Available",
            "open_status": True,
            "priority_rank": PRIORITIES.index(ticket.get("priority")) if ticket.get("priority") in PRIORITIES else -1,
            "primary_expertise_match": primary_match,
            "secondary_expertise_match": secondary_match,
            "specialization_match": specialization_match,
            "experience_sufficient": experience_satisfies_complexity(best.get("experience_level", ""), ticket.get("complexity")),
            "capacity_available": (best.get("current_workload", 0) < best.get("max_concurrent_tickets", 0)),
        }

        evidence = {
            "matched_fields": [f"module:{ticket.get('module')}", f"priority:{ticket.get('priority')}"],
            "keywords": [],
            "scoring_breakdown": {
                "match_score": best.get("match_score"),
                "reason": best.get("match_reason"),
            },
        }

        result = {
            "expert_id": best.get("expert_id"),
            "score": best.get("match_score"),
            "reason": best.get("match_reason"),
            "checks": checks,
            "evidence": evidence,
        }
        return envelope_success(result, sources=sources)


async def validate_assignment_rules_impl(
    ticket_id: str,
    expert_id: str
) -> Dict[str, Any]:
    """
    Preflight validation that an intended assignment complies with dispatcher rules.
    """
    sources = []

    async with build_client() as client:
        t_resp = await api_get(client, f"/tickets/{ticket_id}")
        sources.append(f"GET /tickets/{ticket_id}")
        if t_resp.status_code != 200:
            return envelope_error("NOT_FOUND", f"Ticket {ticket_id} not found", sources=sources)
        ticket = t_resp.json()

        e_resp = await api_get(client, f"/experts/{expert_id}")
        sources.append(f"GET /experts/{expert_id}")
        if e_resp.status_code != 200:
            return envelope_error("NOT_FOUND", f"Expert {expert_id} not found", sources=sources)
        expert = e_resp.json()

        w_resp = await api_get(client, f"/experts/{expert_id}/workload")
        sources.append(f"GET /experts/{expert_id}/workload")
        if w_resp.status_code != 200:
            return envelope_error("API_ERROR", f"Workload API returned {w_resp.status_code}", sources=sources)
        workload = w_resp.json()

        violations = []
        checks = {
            "availability": expert.get("availability_status") == "Available",
            "open_status": ticket.get("status") == "Open",
            "capacity_available": workload.get("current_tickets", 0) < workload.get("max_concurrent_tickets", 0),
            "experience_sufficient": experience_satisfies_complexity(expert.get("experience_level", ""), ticket.get("complexity")),
            "primary_expertise_match": (str(expert.get("primary_expertise", "")).lower() in str(ticket.get("module", "")).lower()) or (str(ticket.get("module", "")).lower() in str(expert.get("primary_expertise", "")).lower()),
            "secondary_expertise_match": False,
            "specialization_match": False,
            "priority_rank": PRIORITIES.index(ticket.get("priority")) if ticket.get("priority") in PRIORITIES else -1,
        }

        if not checks["open_status"]:
            violations.append({"rule": "open_only", "detail": f"Ticket status={ticket.get('status')}"})
        if not checks["availability"]:
            violations.append({"rule": "availability_only", "detail": f"Expert availability={expert.get('availability_status')}"})
        if not checks["capacity_available"]:
            violations.append({"rule": "max_concurrent_tickets", "detail": "Expert at capacity"})
        if not checks["experience_sufficient"]:
            violations.append({"rule": "experience_vs_complexity", "detail": f"{expert.get('experience_level')} insufficient for {ticket.get('complexity')}"})

        allowed = len(violations) == 0
        result = {
            "allowed": allowed,
            "violations": violations,
            "reason_hint": "" if allowed else "Assignment blocked by rule violations",
            "checks": checks,
        }
        return envelope_success(result, sources=sources)


async def create_assignment_impl(
    ticket_id: str,
    expert_id: str,
    reason: str,
    idempotency_key: Optional[str] = None
) -> Dict[str, Any]:
    """
    SIDE EFFECT: Create a new assignment. Persists reason in assignment_notes.
    """
    sources = []

    payload = {
        "ticket_id": ticket_id,
        "expert_id": expert_id,
        "assignment_notes": reason,
    }

    async with build_client() as client:
        resp = await api_post(client, "/assignments", json=payload)
        sources.append(f"POST /assignments {payload}")
        if resp.status_code not in (200, 201):
            try:
                detail = resp.json().get("detail", "")
            except Exception:
                detail = resp.text
            return envelope_error("API_ERROR", f"Create assignment failed: {resp.status_code} {detail}", sources=sources)

        data = resp.json()
        result = {
            "assignment_id": data.get("assignment_id"),
            "status": "Assigned",
            "ticket_id": data.get("ticket_id"),
            "expert_id": data.get("expert_id"),
            "reason": data.get("assignment_notes"),
            "created_at": data.get("assigned_date"),
        }
        return envelope_success(result, sources=sources)


async def auto_dispatch_open_tickets_impl(
    limit: int = 50,
    priorities: Optional[List[str]] = None,
    module: Optional[str] = None,
    strategy: str = "balanced",
    dry_run: bool = False,
    idempotency_key: Optional[str] = None
) -> Dict[str, Any]:
    """
    SIDE EFFECT: End-to-end dispatcher. Highest-priority-first ordering; dry_run supported.
    """
    if priorities is None:
        priorities = PRIORITIES
    
    sources = []
    dispatched: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []

    async with build_client() as client:
        # Gather open tickets by priority ordering
        tickets: List[Dict[str, Any]] = []
        for pr in priorities:
            if len(tickets) >= limit:
                break
            page = 1
            page_size = min(limit, 100)
            while len(tickets) < limit:
                params: Dict[str, Any] = {
                    "page": page,
                    "page_size": page_size,
                    "status": "Open",
                    "priority": pr,
                }
                if module:
                    params["module"] = module
                t_resp = await api_get(client, "/tickets", params=params)
                sources.append(f"GET /tickets?{params}")
                if t_resp.status_code != 200:
                    skipped.append({"ticket_id": None, "cause": f"Tickets API error {t_resp.status_code}"})
                    break
                data = t_resp.json()
                items = data.get("items", [])
                tickets.extend(items)
                total_pages = data.get("total_pages") or 1
                page += 1
                if page > total_pages or len(tickets) >= limit:
                    break

        # Process each ticket
        for ticket in tickets[:limit]:
            tid = ticket.get("incident_id") or ticket.get("ticket_id") or ""
            if not tid:
                skipped.append({"ticket_id": None, "cause": "Missing ticket_id"})
                continue

            # Match
            s_resp = await api_get(client, f"/tickets/{tid}/suggest-experts", params={"limit": 5})
            sources.append(f"GET /tickets/{tid}/suggest-experts?limit=5")
            if s_resp.status_code != 200:
                skipped.append({"ticket_id": tid, "cause": f"Suggestions API error {s_resp.status_code}"})
                continue
            suggestions = s_resp.json()
            if not suggestions:
                skipped.append({"ticket_id": tid, "cause": "No suggestions"})
                continue
            best = suggestions[0]

            # Validate
            v_result = await validate_assignment_rules_impl(tid, best.get("expert_id"))
            if not v_result.get("success"):
                skipped.append({"ticket_id": tid, "cause": v_result.get("error", {}).get("message", "Validation error"), "checks_snapshot": v_result.get("data", {}).get("checks", {})})
                continue
            if not v_result["data"]["allowed"]:
                skipped.append({"ticket_id": tid, "cause": "Rule violations", "checks_snapshot": v_result["data"]["checks"], "violations": v_result["data"]["violations"]})
                continue

            # Build reason
            capacity_snapshot = f"{best.get('current_workload', 0)}/{best.get('max_concurrent_tickets', 0)}"
            reason = f"{best.get('match_reason', '')}. Capacity {capacity_snapshot}. Module {ticket.get('module')}, Priority {ticket.get('priority')}."

            if dry_run:
                dispatched.append({"ticket_id": tid, "expert_id": best.get("expert_id"), "assignment_id": None, "reason": reason, "checks_snapshot": v_result["data"]["checks"]})
            else:
                payload = {
                    "ticket_id": tid,
                    "expert_id": best.get("expert_id"),
                    "assignment_notes": reason,
                }
                c_resp = await api_post(client, "/assignments", json=payload)
                sources.append(f"POST /assignments {payload}")
                if c_resp.status_code not in (200, 201):
                    skipped.append({"ticket_id": tid, "cause": f"Create assignment failed {c_resp.status_code}", "checks_snapshot": v_result["data"]["checks"]})
                    continue
                c_data = c_resp.json()
                dispatched.append({
                    "ticket_id": tid,
                    "expert_id": c_data.get("expert_id"),
                    "assignment_id": c_data.get("assignment_id"),
                    "reason": c_data.get("assignment_notes"),
                    "checks_snapshot": v_result["data"]["checks"],
                })

        stats = {
            "total_open_considered": len(tickets),
            "assigned_count": len(dispatched),
            "skipped_count": len(skipped),
        }
        data = {"dispatched": dispatched, "skipped": skipped, "stats": stats}
        meta_extra = {"dry_run": dry_run}
        return envelope_success(data, sources=sources, meta_extra=meta_extra)


# ============================================================================
# MCP SERVER SETUP - Register core functions as MCP tools
# ============================================================================

app = FastMCP(name="ticket-dispatcher-mcp", version="0.1.0")


@app.tool()
async def list_open_tickets(
    priority: Optional[str] = None,
    module: Optional[str] = None,
    limit: int = 50
) -> Dict[str, Any]:
    """
    Fetch open tickets, optionally filtered by single priority or module, with pagination aggregation.
    
    Args:
        priority: Optional single priority filter (Critical, High, Medium, Low)
        module: Optional module filter
        limit: Max tickets to return (aggregates pages), minimum 1
    """
    return await list_open_tickets_impl(priority=priority, module=module, limit=limit)


@app.tool()
async def list_available_experts(
    primary_expertise: Optional[str] = None,
    limit: int = 50
) -> Dict[str, Any]:
    """
    Fetch experts with availability_status=Available, optional primary_expertise filter.
    
    Args:
        primary_expertise: Optional filter for primary expertise
        limit: Max experts to return (aggregates pages), minimum 1
    """
    return await list_available_experts_impl(primary_expertise=primary_expertise, limit=limit)


@app.tool()
async def match_ticket_to_expert(
    ticket_id: str,
    strategy: str = "balanced",
    limit: int = 5
) -> Dict[str, Any]:
    """
    Compute best expert for a ticket using backend suggestion service + rule checks.
    
    Args:
        ticket_id: Incident ID of the ticket
        strategy: Matching strategy (strict, balanced, secondary_allowed) - informational only
        limit: Suggestions to fetch (default 5), minimum 1
    """
    return await match_ticket_to_expert_impl(ticket_id=ticket_id, strategy=strategy, limit=limit)


@app.tool()
async def validate_assignment_rules(
    ticket_id: str,
    expert_id: str
) -> Dict[str, Any]:
    """
    Preflight validation that an intended assignment complies with dispatcher rules.
    
    Args:
        ticket_id: The ticket ID to validate
        expert_id: The expert ID to validate
    """
    return await validate_assignment_rules_impl(ticket_id=ticket_id, expert_id=expert_id)


@app.tool()
async def create_assignment(
    ticket_id: str,
    expert_id: str,
    reason: str,
    idempotency_key: Optional[str] = None
) -> Dict[str, Any]:
    """
    SIDE EFFECT: Create a new assignment. Persists reason in assignment_notes.
    
    Args:
        ticket_id: Incident ID
        expert_id: The expert ID to assign
        reason: Reason for the assignment
        idempotency_key: Optional idempotency key
    """
    return await create_assignment_impl(ticket_id=ticket_id, expert_id=expert_id, reason=reason, idempotency_key=idempotency_key)


@app.tool()
async def auto_dispatch_open_tickets(
    limit: int = 50,
    priorities: Optional[List[str]] = None,
    module: Optional[str] = None,
    strategy: str = "balanced",
    dry_run: bool = False,
    idempotency_key: Optional[str] = None
) -> Dict[str, Any]:
    """
    SIDE EFFECT: End-to-end dispatcher. Highest-priority-first ordering; dry_run supported.
    
    Args:
        limit: Maximum tickets to process, minimum 1
        priorities: List of priorities to filter (Critical, High, Medium, Low)
        module: Optional module filter
        strategy: Matching strategy (strict, balanced, secondary_allowed)
        dry_run: If true, don't create assignments
        idempotency_key: Optional idempotency key
    """
    return await auto_dispatch_open_tickets_impl(
        limit=limit,
        priorities=priorities,
        module=module,
        strategy=strategy,
        dry_run=dry_run,
        idempotency_key=idempotency_key
    )


if __name__ == "__main__":
    # FastMCP runs over stdio
    app.run()
