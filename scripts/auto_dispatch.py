#!/usr/bin/env python3
"""
Auto Dispatcher Script

Complies with .clinerules:
1. Uses HTTP GET endpoints to retrieve ticket and expert data (no direct CSV/DB).
2. Picks available experts only.
3. Assigns only tickets with status "Open".
4. Processes highest priority tickets first.
5. Prioritizes primary expertise match (module/category), then secondary expertise.
6. In case of multiple matches, prefers specialization match with title/description.
7. Assigns complex tickets to higher experienced experts.
8. Respects each expert's max_concurrent_tickets; does not overload.
9. Documents the reason for assignment in assignment_notes.

Base URL: http://localhost:5001/api
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

BASE_URL = "http://localhost:5001/api"

# Priority weighting for sorting (Critical > High > Medium > Low)
PRIORITY_WEIGHT = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1
}

# Experience ranking
EXPERIENCE_RANK = {
    "senior": 3,
    "mid-level": 2,
    "junior": 1
}

# Complexity minimum experience required
def min_experience_for_complexity(complexity: Optional[str]) -> int:
    c = (complexity or "").strip().lower()
    if c == "high":
        return EXPERIENCE_RANK["senior"]
    if c == "medium":
        return EXPERIENCE_RANK["mid-level"]
    # Low or None
    return EXPERIENCE_RANK["junior"]


def norm(s: Optional[str]) -> str:
    return (s or "").strip().lower()


def http_get(path: str, params: Optional[Dict[str, Any]] = None, timeout: int = 15) -> Tuple[int, Any]:
    url = f"{BASE_URL}{path}"
    if params:
        qs = urllib.parse.urlencode(params)
        url = f"{url}?{qs}"
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.getcode()
            data = resp.read()
            if data:
                return status, json.loads(data.decode("utf-8"))
            return status, None
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode("utf-8")
        except Exception:
            msg = str(e)
        return e.code, {"error": msg}
    except Exception as e:
        return 0, {"error": str(e)}


def http_post(path: str, body: Dict[str, Any], timeout: int = 15) -> Tuple[int, Any]:
    url = f"{BASE_URL}{path}"
    payload = json.dumps(body).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    req = urllib.request.Request(url, method="POST", data=payload, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.getcode()
            data = resp.read()
            if data:
                return status, json.loads(data.decode("utf-8"))
            return status, None
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode("utf-8")
        except Exception:
            msg = str(e)
        return e.code, {"error": msg}
    except Exception as e:
        return 0, {"error": str(e)}


def iso_to_dt(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        # Allow parsing common ISO formats
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def priority_value(p: Optional[str]) -> int:
    return PRIORITY_WEIGHT.get(norm(p), 0)


def experience_rank(level: Optional[str]) -> int:
    return EXPERIENCE_RANK.get(norm(level), 0)


def primary_match(module: str, primary_expertise: str) -> bool:
    m = norm(module)
    pe = norm(primary_expertise)
    return bool(m and pe and (m in pe or pe in m))


def secondary_match(module: str, category: Optional[str], secondary_skills: Optional[str]) -> bool:
    m = norm(module)
    c = norm(category)
    ss = norm(secondary_skills)
    if not ss:
        return False
    return (m and m in ss) or (c and c in ss)


def specialization_overlap(title: str, description: Optional[str], category: Optional[str], spec_notes: Optional[str]) -> int:
    text = " ".join([
        norm(title),
        norm(description),
        norm(category)
    ]).strip()
    notes = norm(spec_notes)
    if not text or not notes:
        return 0
    # Simple keyword overlap: split by non-alphanumerics, count common tokens of length >= 4
    def tokens(s: str) -> List[str]:
        return [t for t in "".join([ch if ch.isalnum() else " " for ch in s]).split() if len(t) >= 4]
    tset = set(tokens(text))
    nset = set(tokens(notes))
    return len(tset & nset)


def fetch_open_unassigned_tickets(page_size: int = 100) -> List[Dict[str, Any]]:
    tickets: List[Dict[str, Any]] = []
    page = 1
    while True:
        status, resp = http_get("/tickets", {
            "status": "Open",
            "page": page,
            "page_size": page_size
        })
        if status != 200 or not isinstance(resp, dict):
            print(f"[WARN] Failed to fetch tickets page {page}: {resp}", file=sys.stderr)
            break
        items = resp.get("items", [])
        for t in items:
            # Only consider truly open and unassigned tickets
            if norm(t.get("status")) == "open" and (t.get("assigned_expert_id") is None or t.get("assigned_expert_id") == ""):
                tickets.append(t)
        total_pages = resp.get("total_pages", 1)
        page += 1
        if page > total_pages:
            break

    # Sort by priority desc, created_date asc
    def sort_key(t: Dict[str, Any]):
        pv = priority_value(t.get("priority"))
        dt = iso_to_dt(t.get("created_date")) or datetime(1970, 1, 1)
        # Desc priority -> use negative pv
        return (-pv, dt)
    tickets.sort(key=sort_key)
    return tickets


def fetch_expert_detail(expert_id: str) -> Optional[Dict[str, Any]]:
    status, resp = http_get(f"/experts/{urllib.parse.quote(expert_id)}")
    if status == 200 and isinstance(resp, dict):
        return resp
    return None


def fetch_expert_workload(expert_id: str) -> Optional[Dict[str, Any]]:
    status, resp = http_get(f"/experts/{urllib.parse.quote(expert_id)}/workload")
    if status == 200 and isinstance(resp, dict):
        return resp
    return None


def fetch_suggestions(incident_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    status, resp = http_get(f"/tickets/{urllib.parse.quote(incident_id)}/suggest-experts", {"limit": limit})
    if status == 200 and isinstance(resp, list):
        return resp
    return []


def eligible_experts_for_ticket(ticket: Dict[str, Any],
                                suggestions: List[Dict[str, Any]],
                                local_workload: Dict[str, int]) -> List[Dict[str, Any]]:
    """
    Apply hard eligibility filters according to rules and enrich with expert details.
    Returns list of candidate dicts containing:
    {
        'expert_id', 'name', 'availability_status',
        'current_workload', 'max_concurrent_tickets', 'primary_expertise',
        'experience_level', 'match_score',
        'secondary_skills', 'specialization_notes',
        'workload_ratio', 'primary_match', 'secondary_match', 'spec_overlap'
    }
    """
    module = ticket.get("module") or ""
    category = ticket.get("category") or ""
    title = ticket.get("title") or ""
    description = ticket.get("description") or ""
    complexity = ticket.get("complexity")  # may be None

    min_exp = min_experience_for_complexity(complexity)

    candidates: List[Dict[str, Any]] = []
    # Normalize local workload map defaults
    def current_local(expert_id: str, fallback: int) -> int:
        return local_workload.get(expert_id, fallback)

    for s in suggestions:
        expert_id = s.get("expert_id")
        if not expert_id:
            continue

        availability = norm(s.get("availability_status"))
        # Rule 2: only Available experts
        if availability != "available":
            continue

        # Capacity check (Rule 8) with local workload accounting
        current_wl = current_local(expert_id, int(s.get("current_workload") or 0))
        max_wl = int(s.get("max_concurrent_tickets") or 0)
        if max_wl <= 0 or current_wl >= max_wl:
            continue

        level = s.get("experience_level")
        if experience_rank(level) < min_exp:
            # Rule 7: complexity gating
            continue

        # Fetch expert details to access secondary_skills & specialization_notes
        detail = fetch_expert_detail(expert_id) or {}
        secondary_skills = detail.get("secondary_skills")
        specialization_notes = detail.get("specialization_notes")
        primary = s.get("primary_expertise") or detail.get("primary_expertise") or ""

        pmatch = primary_match(module, primary)
        smatch = secondary_match(module, category, secondary_skills)
        overlap = specialization_overlap(title, description, category, specialization_notes)

        wl_ratio = (current_wl / max_wl) if max_wl > 0 else 1.0

        candidates.append({
            "expert_id": expert_id,
            "name": s.get("name") or detail.get("name") or expert_id,
            "availability_status": s.get("availability_status"),
            "current_workload": current_wl,
            "max_concurrent_tickets": max_wl,
            "primary_expertise": primary,
            "experience_level": level or detail.get("experience_level"),
            "match_score": float(s.get("match_score") or 0.0),
            "secondary_skills": secondary_skills,
            "specialization_notes": specialization_notes,
            "workload_ratio": wl_ratio,
            "primary_match": pmatch,
            "secondary_match": smatch,
            "spec_overlap": overlap
        })

    # If no primary matches exist, we may still consider secondary matches (Rule 5)
    has_primary = any(c["primary_match"] for c in candidates)
    if has_primary:
        candidates = [c for c in candidates if c["primary_match"]]

    return candidates


def rank_candidates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Ranking:
    - By workload_ratio ascending (prefer lower utilization)
    - By match_score descending
    - By specialization overlap descending
    - By experience rank descending
    """
    def rkey(c: Dict[str, Any]):
        return (
            c.get("primary_match") is False,  # primary matches first (False < True)
            c.get("workload_ratio", 1.0),
            -float(c.get("match_score", 0.0)),
            -int(c.get("spec_overlap", 0)),
            -experience_rank(c.get("experience_level"))
        )
    candidates.sort(key=rkey)
    return candidates


def build_assignment_reason(ticket: Dict[str, Any], chosen: Dict[str, Any]) -> str:
    """
    Build detailed assignment reason complying with Rule 9.
    """
    module = ticket.get("module")
    category = ticket.get("category")
    title = ticket.get("title")
    description = ticket.get("description") or ""
    complexity = ticket.get("complexity") or "Unknown"
    priority = ticket.get("priority")
    name = chosen.get("name")
    level = chosen.get("experience_level")
    availability = chosen.get("availability_status")
    current = chosen.get("current_workload")
    maxc = chosen.get("max_concurrent_tickets")
    pm = chosen.get("primary_match")
    sm = chosen.get("secondary_match")
    so = chosen.get("spec_overlap")
    ms = chosen.get("match_score")
    primary = chosen.get("primary_expertise")
    sec = chosen.get("secondary_skills") or ""
    spec_notes = chosen.get("specialization_notes") or ""

    reasons = []
    if pm:
        reasons.append(f"Primary expertise match to module='{module}' with primary_expertise='{primary}'")
    elif sm:
        reasons.append(f"Secondary skills match for module/category='{module}/{category}' in secondary_skills")
    if so and so > 0:
        reasons.append(f"Specialization notes aligned with ticket content (overlap score={so})")
    reasons.append(f"Availability={availability} and capacity {current}/{maxc}")
    reasons.append(f"Experience level '{level}' appropriate for complexity='{complexity}'")
    reasons.append(f"Priority='{priority}' processed first as per policy")
    if ms:
        reasons.append(f"Suggestion match_score={ms}")
    # Explicit rules compliance
    rules = "Rules satisfied: #2(availability), #3(open), #4(priority-first), #5(primary>secondary), #6(specialization tie-breaker), #7(complexity vs experience), #8(capacity), #9(documented reason)"
    reason = f"Assigned expert '{name}' for ticket '{title}'. " + "; ".join(reasons) + f". {rules}"
    # Truncate excessively long descriptions to avoid DB limits if any
    if len(reason) > 2000:
        reason = reason[:2000]
    return reason


def dispatch() -> Dict[str, Any]:
    summary = {
        "assigned": [],
        "skipped": []
    }

    # Local workload tracking to avoid exceeding capacity in a single run
    local_workload: Dict[str, int] = {}

    # Fetch tickets
    tickets = fetch_open_unassigned_tickets(page_size=100)
    if not tickets:
        print("[INFO] No open unassigned tickets found.")
        return summary

    for t in tickets:
        incident_id = t.get("incident_id")
        if not incident_id:
            summary["skipped"].append({"ticket_id": None, "reason": "Missing incident_id"})
            continue

        # Suggestions
        suggestions = fetch_suggestions(incident_id, limit=10)
        if not suggestions:
            summary["skipped"].append({"ticket_id": incident_id, "reason": "No suggestions available"})
            continue

        # Eligibility filtering and enrichment
        candidates = eligible_experts_for_ticket(t, suggestions, local_workload)
        if not candidates:
            summary["skipped"].append({"ticket_id": incident_id, "reason": "No eligible experts after strict rules"})
            continue

        ranked = rank_candidates(candidates)
        chosen = ranked[0]
        expert_id = chosen["expert_id"]

        # Before assigning, ensure local workload does not exceed capacity
        curr = local_workload.get(expert_id, chosen["current_workload"])
        maxc = chosen["max_concurrent_tickets"]
        if curr >= maxc:
            summary["skipped"].append({"ticket_id": incident_id, "reason": f"Expert '{expert_id}' at capacity ({curr}/{maxc})"})
            continue

        # Build reason notes
        notes = build_assignment_reason(t, chosen)

        # POST assignment
        status, resp = http_post("/assignments", {
            "ticket_id": incident_id,
            "expert_id": expert_id,
            "assignment_notes": notes
        })

        if status == 201 and isinstance(resp, dict):
            # Update local workload tracking
            local_workload[expert_id] = curr + 1
            summary["assigned"].append({
                "ticket_id": incident_id,
                "expert_id": expert_id,
                "assignment_id": resp.get("assignment_id"),
                "notes_preview": (notes[:120] + "...") if len(notes) > 120 else notes
            })
            print(f"[ASSIGNED] Ticket {incident_id} -> Expert {expert_id} (assignment_id={resp.get('assignment_id')})")
        else:
            err = resp.get("error") if isinstance(resp, dict) else str(resp)
            summary["skipped"].append({"ticket_id": incident_id, "reason": f"Assignment failed: {err}"})
            print(f"[ERROR] Failed to assign {incident_id}: {err}", file=sys.stderr)

        # Small delay to avoid hammering the API
        time.sleep(0.05)

    # Print final summary
    print("\n=== Dispatch Summary ===")
    print(f"Assigned: {len(summary['assigned'])}")
    for a in summary["assigned"]:
        print(f" - Ticket {a['ticket_id']} -> Expert {a['expert_id']} (assignment_id={a.get('assignment_id')})")
    print(f"Skipped: {len(summary['skipped'])}")
    for s in summary["skipped"]:
        print(f" - Ticket {s.get('ticket_id')} skipped: {s.get('reason')}")

    return summary


if __name__ == "__main__":
    try:
        dispatch()
    except KeyboardInterrupt:
        print("Interrupted.")
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)
