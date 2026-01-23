# 📚 Ticket Dispatcher Service - Architecture Learning Guide

> **How to Use This Guide**: This document is designed for manual, section-by-section learning. Read each section at your own pace, understand the concepts, then move to the next section. Code snippets include detailed inline comments to help you understand what each part does.

---

## 📑 Table of Contents

1. [Introduction & Overview](#1-introduction--overview)
2. [MCP Server Architecture](#2-mcp-server-architecture)
3. [Backend Business Logic Layer](#3-backend-business-logic-layer)
4. [Testing Strategy](#4-testing-strategy)
5. [Code-to-Test Mapping](#5-code-to-test-mapping)
6. [Architecture Patterns](#6-architecture-patterns)
7. [Quick Reference](#7-quick-reference)

---

## 1. Introduction & Overview

### 1.1 What is This System?

The Ticket Dispatcher Service is an intelligent support ticket assignment system that:
- **Receives** support tickets with various priorities and complexities
- **Matches** tickets to the most suitable experts based on skills, availability, and workload
- **Assigns** tickets following business rules (availability, capacity, expertise match)
- **Tracks** assignments and provides analytics

### 1.2 System Architecture Layers

```
┌─────────────────────────────────────────────────────────┐
│  MCP Server Layer (server.py)                          │
│  - Exposes 6 MCP tools via stdio protocol              │
│  - Uses httpx to call REST API                         │
└─────────────────────────────────────────────────────────┘
                         ↓ HTTP Calls
┌─────────────────────────────────────────────────────────┐
│  REST API Layer (main.py + routers/)                   │
│  - FastAPI application with 4 routers                  │
│  - Handles HTTP requests and responses                 │
└─────────────────────────────────────────────────────────┘
                         ↓ Function Calls
┌─────────────────────────────────────────────────────────┐
│  Service Layer (services/)                             │
│  - Business logic and validation                       │
│  - Smart matching algorithm                            │
│  - Assignment rules enforcement                        │
└─────────────────────────────────────────────────────────┘
                         ↓ SQL Queries
┌─────────────────────────────────────────────────────────┐
│  Database Layer (database.py + ticket_dispatcher.db)   │
│  - SQLite database with 3 tables                       │
│  - tickets, experts, ticket_assignments                │
└─────────────────────────────────────────────────────────┘
```

### 1.3 Key Technologies

| Technology | Version | Purpose |
|------------|---------|---------|
| **FastMCP** | ≥2.14.0 | MCP server framework with stdio protocol |
| **FastAPI** | 0.128.0 | REST API framework |
| **httpx** | Latest | Async HTTP client (for MCP server to call API) |
| **SQLite** | 3.x | Embedded database |
| **uvicorn** | Latest | ASGI web server |
| **Pydantic** | v2 | Data validation and schemas |

---

## 2. MCP Server Architecture

### 2.1 What is MCP (Model Context Protocol)?

MCP is a protocol that allows AI models to interact with tools and resources through a standardized interface. Our MCP server exposes dispatcher functionality as callable tools that can be invoked by AI assistants.

**Key Concept**: MCP tools are functions that can be called with structured inputs and return structured outputs.

### 2.2 File Structure

```
mcp_server/
├── __init__.py              # Makes mcp_server a Python package
├── server.py               # Main MCP server with 6 tools
└── utils/
    ├── __init__.py         # Makes utils a Python package
    └── http.py            # HTTP client utilities
```

### 2.3 The `*_impl` Pattern (Critical for Testing!)

**Problem**: MCP decorators (`@mcp.tool`) create wrapped functions that aren't directly callable in tests.

**Solution**: Separate core logic into `*_impl` functions that MCP decorators delegate to.

```python
# ❌ WRONG: Can't easily test this
@mcp.tool()
def list_open_tickets(status: str = "Open", priority: str | None = None):
    # All logic here - hard to test without MCP runtime
    response = httpx.get(...)
    return response.json()

# ✅ RIGHT: Testable pattern
def list_open_tickets_impl(
    status: str = "Open",
    priority: str | None = None,
    base_url: str = API_BASE_URL
) -> dict:
    """Core logic - directly testable"""
    response = httpx.get(f"{base_url}/tickets", params={"status": status, "priority": priority})
    return response.json()

@mcp.tool()
def list_open_tickets(status: str = "Open", priority: str | None = None) -> dict:
    """MCP decorator just delegates to *_impl function"""
    return list_open_tickets_impl(status, priority)
```

**Why This Matters**:
- ✅ Tests can import and call `*_impl` functions directly
- ✅ No need for MCP runtime in tests
- ✅ Easy to mock HTTP calls
- ✅ Clear separation: MCP interface vs business logic

### 2.4 MCP Tool #1: list_open_tickets

**Purpose**: Retrieve tickets filtered by status and priority.

**File**: `mcp_server/server.py` (lines 48-73)

```python
def list_open_tickets_impl(
    status: str = "Open",
    priority: str | None = None,
    base_url: str = API_BASE_URL
) -> dict:
    """
    Core implementation for listing tickets.
    
    Args:
        status: Ticket status filter (default: "Open")
        priority: Optional priority filter (Critical, High, Medium, Low)
        base_url: API base URL (injected for testing)
    
    Returns:
        dict with 'success', 'data', 'total_count', 'message'
    """
    try:
        # Build query parameters
        params = {"status": status}
        if priority:
            params["priority"] = priority
        
        # Call REST API endpoint
        data = api_get(f"{base_url}/tickets", params)
        
        # Return success envelope
        return envelope_success(
            data=data.get("data", []),
            total_count=data.get("total_count", 0),
            message=f"Found {data.get('total_count', 0)} tickets"
        )
    except Exception as e:
        return envelope_error(str(e))

# MCP decorator wrapper
@mcp.tool()
def list_open_tickets(status: str = "Open", priority: str | None = None) -> dict:
    """List tickets filtered by status and priority (MCP interface)"""
    return list_open_tickets_impl(status, priority)
```

**What It Does**:
1. Accepts `status` (default "Open") and optional `priority` filter
2. Constructs query parameters for API call
3. Calls `GET /api/tickets` via `api_get()` helper
4. Wraps response in success envelope with `data`, `total_count`, `message`
5. Catches exceptions and returns error envelope

**Calls This API Endpoint**: `GET /api/tickets` (defined in `routers/tickets.py`)

**Used By Test**: `scripts/test_mcp_tools.py` → `test_list_open_tickets()`

---

### 2.5 MCP Tool #2: list_available_experts

**Purpose**: Retrieve experts filtered by availability and expertise.

**File**: `mcp_server/server.py` (lines 76-101)

```python
def list_available_experts_impl(
    availability: str = "Available",
    expertise: str | None = None,
    base_url: str = API_BASE_URL
) -> dict:
    """
    Core implementation for listing experts.
    
    Args:
        availability: Filter by availability status (Available, Busy, Unavailable)
        expertise: Optional filter by primary expertise area
        base_url: API base URL
    
    Returns:
        dict with 'success', 'data', 'total_count', 'message'
    """
    try:
        # Build query parameters
        params = {"availability": availability}
        if expertise:
            params["expertise"] = expertise
        
        # Call REST API endpoint
        data = api_get(f"{base_url}/experts", params)
        
        # Return success envelope
        return envelope_success(
            data=data.get("data", []),
            total_count=data.get("total_count", 0),
            message=f"Found {data.get('total_count', 0)} available experts"
        )
    except Exception as e:
        return envelope_error(str(e))

# MCP decorator wrapper
@mcp.tool()
def list_available_experts(availability: str = "Available", expertise: str | None = None) -> dict:
    """List experts filtered by availability and expertise (MCP interface)"""
    return list_available_experts_impl(availability, expertise)
```

**What It Does**:
1. Accepts `availability` (default "Available") and optional `expertise` filter
2. Constructs query parameters for API call
3. Calls `GET /api/experts` via `api_get()` helper
4. Returns list of experts with their skills, availability, and workload

**Calls This API Endpoint**: `GET /api/experts` (defined in `routers/experts.py`)

**Used By Test**: `scripts/test_mcp_tools.py` → `test_list_available_experts()`

---

### 2.6 MCP Tool #3: match_ticket_to_expert

**Purpose**: Find the best expert match for a ticket using intelligent scoring algorithm.

**File**: `mcp_server/server.py` (lines 104-162)

```python
def match_ticket_to_expert_impl(
    ticket_id: str,
    base_url: str = API_BASE_URL
) -> dict:
    """
    Core implementation for matching ticket to expert.
    
    This uses the backend's smart matching algorithm that scores experts based on:
    - Primary expertise match: +50 points
    - Secondary skills match: +20 points per skill
    - Availability status: Available +30, Busy +10, Unavailable +0
    - Workload: <50% +20, 50-80% +10, >80% +0
    - Experience level: Senior +15, Mid +10, Junior +5
    
    Args:
        ticket_id: The ticket to match
        base_url: API base URL
    
    Returns:
        dict with 'success', 'data' (suggested experts), 'message'
    """
    try:
        # Get ticket details
        ticket_data = api_get(f"{base_url}/tickets/{ticket_id}")
        if not ticket_data.get("success"):
            return envelope_error(f"Ticket {ticket_id} not found")
        
        ticket = ticket_data["data"]
        
        # Call smart matching endpoint
        suggestions_data = api_get(f"{base_url}/tickets/{ticket_id}/suggest-experts")
        
        if not suggestions_data.get("success"):
            return envelope_error("No expert suggestions available")
        
        suggestions = suggestions_data["data"]
        
        # Format response with ticket context
        return envelope_success(
            data={
                "ticket": {
                    "id": ticket["incident_id"],
                    "title": ticket["title"],
                    "module": ticket["module"],
                    "category": ticket["category"],
                    "priority": ticket["priority"],
                    "complexity": ticket["complexity"]
                },
                "suggested_experts": suggestions[:5],  # Top 5 matches
                "total_suggestions": len(suggestions)
            },
            message=f"Found {len(suggestions)} expert suggestions for ticket {ticket_id}"
        )
    except Exception as e:
        return envelope_error(str(e))

# MCP decorator wrapper
@mcp.tool()
def match_ticket_to_expert(ticket_id: str) -> dict:
    """Match a ticket to suitable experts (MCP interface)"""
    return match_ticket_to_expert_impl(ticket_id)
```

**What It Does**:
1. Fetches ticket details via `GET /api/tickets/{ticket_id}`
2. Calls smart matching endpoint `GET /api/tickets/{ticket_id}/suggest-experts`
3. Backend's `MatchingService.suggest_experts()` scores all experts
4. Returns top 5 expert suggestions with scores and reasoning

**Scoring Algorithm** (in `services/matching_service.py`):
```python
# Primary expertise exact match
if expert.primary_expertise == ticket.module:
    score += 50

# Secondary skills match
for skill in expert.secondary_skills:
    if skill in [ticket.module, ticket.category]:
        score += 20

# Availability bonus
if expert.availability_status == "Available":
    score += 30
elif expert.availability_status == "Busy":
    score += 10

# Workload bonus (lower is better)
if workload_percentage < 50:
    score += 20
elif workload_percentage < 80:
    score += 10

# Experience level bonus
if expert.experience_level == "Senior":
    score += 15
elif expert.experience_level == "Mid":
    score += 10
elif expert.experience_level == "Junior":
    score += 5
```

**Calls These API Endpoints**:
- `GET /api/tickets/{ticket_id}` (routers/tickets.py)
- `GET /api/tickets/{ticket_id}/suggest-experts` (routers/tickets.py → services/matching_service.py)

**Used By Test**: `scripts/test_mcp_tools.py` → `test_match_ticket_to_expert()`

---

### 2.7 MCP Tool #4: validate_assignment_rules

**Purpose**: Validate if a ticket can be assigned to an expert based on business rules.

**File**: `mcp_server/server.py` (lines 165-300)

```python
def validate_assignment_rules_impl(
    ticket_id: str,
    expert_id: int,
    base_url: str = API_BASE_URL
) -> dict:
    """
    Core implementation for validating assignment rules.
    
    Validates 6 critical business rules:
    1. Ticket exists and is "Open"
    2. Expert exists
    3. Expert is "Available" (not Busy or Unavailable)
    4. Expert has capacity (current_tickets < max_concurrent_tickets)
    5. Expert's experience level matches ticket complexity
    6. Expert has relevant skills (primary or secondary)
    
    Args:
        ticket_id: The ticket to assign
        expert_id: The expert to assign to
        base_url: API base URL
    
    Returns:
        dict with 'valid' (bool), 'reasons' (list), 'ticket', 'expert'
    """
    try:
        # Fetch ticket
        ticket_response = api_get(f"{base_url}/tickets/{ticket_id}")
        if not ticket_response.get("success"):
            return envelope_error(f"Ticket {ticket_id} not found")
        
        ticket = ticket_response["data"]
        
        # Fetch expert with workload
        expert_response = api_get(f"{base_url}/experts/{expert_id}")
        if not expert_response.get("success"):
            return envelope_error(f"Expert {expert_id} not found")
        
        expert = expert_response["data"]
        
        # Initialize validation results
        reasons = []
        is_valid = True
        
        # Rule 1: Ticket must be Open
        if ticket["status"] != "Open":
            is_valid = False
            reasons.append(f"❌ Ticket status is '{ticket['status']}' (must be 'Open')")
        else:
            reasons.append("✅ Ticket status is 'Open'")
        
        # Rule 2: Expert must be Available
        if expert["availability_status"] != "Available":
            is_valid = False
            reasons.append(f"❌ Expert is '{expert['availability_status']}' (must be 'Available')")
        else:
            reasons.append("✅ Expert is 'Available'")
        
        # Rule 3: Expert must have capacity
        current_tickets = expert.get("current_tickets", 0)
        max_tickets = expert.get("max_concurrent_tickets", 5)
        if current_tickets >= max_tickets:
            is_valid = False
            reasons.append(f"❌ Expert at capacity ({current_tickets}/{max_tickets})")
        else:
            reasons.append(f"✅ Expert has capacity ({current_tickets}/{max_tickets})")
        
        # Rule 4: Experience level must match complexity
        if not experience_satisfies_complexity(
            expert["experience_level"], 
            ticket["complexity"]
        ):
            is_valid = False
            reasons.append(
                f"❌ Experience mismatch: {expert['experience_level']} expert "
                f"cannot handle {ticket['complexity']} complexity"
            )
        else:
            reasons.append(
                f"✅ Experience match: {expert['experience_level']} can handle "
                f"{ticket['complexity']} complexity"
            )
        
        # Rule 5: Expert must have relevant skills
        has_primary = expert["primary_expertise"] == ticket["module"]
        has_secondary = any(
            skill in [ticket["module"], ticket["category"]] 
            for skill in expert.get("secondary_skills", [])
        )
        
        if has_primary:
            reasons.append(f"✅ Primary expertise matches ticket module ({ticket['module']})")
        elif has_secondary:
            reasons.append(f"✅ Secondary skills cover ticket requirements")
        else:
            is_valid = False
            reasons.append(
                f"❌ Expert lacks relevant skills for {ticket['module']} / {ticket['category']}"
            )
        
        # Return validation result
        return envelope_success(
            data={
                "valid": is_valid,
                "reasons": reasons,
                "ticket_summary": {
                    "id": ticket["incident_id"],
                    "title": ticket["title"],
                    "status": ticket["status"],
                    "priority": ticket["priority"],
                    "complexity": ticket["complexity"],
                    "module": ticket["module"]
                },
                "expert_summary": {
                    "id": expert["expert_id"],
                    "name": expert["name"],
                    "availability": expert["availability_status"],
                    "workload": f"{current_tickets}/{max_tickets}",
                    "experience": expert["experience_level"],
                    "primary_expertise": expert["primary_expertise"]
                }
            },
            message="Assignment validation completed"
        )
    except Exception as e:
        return envelope_error(str(e))

# MCP decorator wrapper
@mcp.tool()
def validate_assignment_rules(ticket_id: str, expert_id: int) -> dict:
    """Validate if assignment satisfies business rules (MCP interface)"""
    return validate_assignment_rules_impl(ticket_id, expert_id)
```

**Helper Function: experience_satisfies_complexity()**

```python
def experience_satisfies_complexity(experience: str, complexity: str) -> bool:
    """
    Check if expert's experience level is sufficient for ticket complexity.
    
    Rules:
    - Senior experts: Can handle any complexity (Low, Medium, High)
    - Mid-level experts: Can handle Low and Medium (not High)
    - Junior experts: Can only handle Low complexity
    """
    EXPERIENCE_LEVELS = {
        "Senior": ["Low", "Medium", "High"],
        "Mid": ["Low", "Medium"],
        "Junior": ["Low"]
    }
    return complexity in EXPERIENCE_LEVELS.get(experience, [])
```

**What It Does**:
1. Fetches ticket and expert data from API
2. Validates 5 business rules sequentially
3. Collects validation results (✅ or ❌) for each rule
4. Returns overall `valid` boolean + detailed reasons list
5. Provides summary of ticket and expert for context

**Why This Matters**: Prevents invalid assignments that would violate business constraints (overloaded experts, skill mismatches, complexity mismatches).

**Calls These API Endpoints**:
- `GET /api/tickets/{ticket_id}`
- `GET /api/experts/{expert_id}`

**Used By Test**: `scripts/test_mcp_tools.py` → `test_validate_assignment_rules()`

---

### 2.8 MCP Tool #5: create_assignment

**Purpose**: Create a ticket-to-expert assignment in the database.

**File**: `mcp_server/server.py` (lines 303-357)

```python
def create_assignment_impl(
    ticket_id: str,
    expert_id: int,
    assignment_reason: str,
    base_url: str = API_BASE_URL
) -> dict:
    """
    Core implementation for creating assignment.
    
    Creates a new record in the ticket_assignments table linking
    a ticket to an expert, with reasoning for the assignment.
    
    Args:
        ticket_id: Ticket to assign
        expert_id: Expert to assign to
        assignment_reason: Explanation of why this expert was chosen
        base_url: API base URL
    
    Returns:
        dict with assignment details
    """
    try:
        # Prepare assignment data
        assignment_data = {
            "ticket_id": ticket_id,
            "expert_id": expert_id,
            "assignment_reason": assignment_reason
        }
        
        # Call assignment creation endpoint
        result = api_post(
            f"{base_url}/assignments",
            assignment_data
        )
        
        if not result.get("success"):
            return envelope_error(result.get("message", "Assignment failed"))
        
        assignment = result["data"]
        
        return envelope_success(
            data=assignment,
            message=f"Successfully assigned ticket {ticket_id} to expert {expert_id}"
        )
    except Exception as e:
        return envelope_error(str(e))

# MCP decorator wrapper
@mcp.tool()
def create_assignment(
    ticket_id: str,
    expert_id: int,
    assignment_reason: str
) -> dict:
    """Create a ticket assignment (MCP interface)"""
    return create_assignment_impl(ticket_id, expert_id, assignment_reason)
```

**What It Does**:
1. Prepares assignment payload with ticket_id, expert_id, reason
2. Calls `POST /api/assignments` endpoint
3. Backend validates and creates database record
4. Returns created assignment with auto-generated assignment_id

**Database Changes**: Inserts row into `ticket_assignments` table:
```sql
INSERT INTO ticket_assignments (
    ticket_id, 
    expert_id, 
    assigned_date, 
    assignment_reason
) VALUES (?, ?, CURRENT_TIMESTAMP, ?)
```

**Calls This API Endpoint**: `POST /api/assignments` (routers/assignments.py → services/assignment_service.py)

**Used By Test**: `scripts/test_rest_api.py` → `test_workflow()` step 7

---

### 2.9 MCP Tool #6: auto_dispatch_open_tickets

**Purpose**: Automatically assign all open tickets to best-matched experts.

**File**: `mcp_server/server.py` (lines 360-476)

```python
def auto_dispatch_open_tickets_impl(
    max_assignments: int = 10,
    base_url: str = API_BASE_URL
) -> dict:
    """
    Core implementation for auto-dispatching tickets.
    
    Algorithm:
    1. Fetch all Open tickets sorted by priority (Critical > High > Medium > Low)
    2. For each ticket:
       a. Get expert suggestions from matching algorithm
       b. Validate each suggested expert against business rules
       c. Assign to first valid expert
       d. Track successes and failures
    3. Return summary of assignments made
    
    Args:
        max_assignments: Maximum tickets to assign in one run
        base_url: API base URL
    
    Returns:
        dict with assignment summary and detailed results
    """
    try:
        # Get open tickets (sorted by priority)
        tickets_response = api_get(
            f"{base_url}/tickets",
            {"status": "Open", "limit": max_assignments}
        )
        
        if not tickets_response.get("success"):
            return envelope_error("Failed to fetch open tickets")
        
        tickets = tickets_response["data"]
        
        if not tickets:
            return envelope_success(
                data={"assignments": [], "summary": {}},
                message="No open tickets to assign"
            )
        
        # Track results
        assignments = []
        failed_assignments = []
        
        # Process each ticket
        for ticket in tickets:
            ticket_id = ticket["incident_id"]
            
            try:
                # Get expert suggestions
                suggestions = api_get(
                    f"{base_url}/tickets/{ticket_id}/suggest-experts"
                )
                
                if not suggestions.get("success") or not suggestions["data"]:
                    failed_assignments.append({
                        "ticket_id": ticket_id,
                        "reason": "No expert suggestions available"
                    })
                    continue
                
                # Try each suggested expert until valid assignment found
                assigned = False
                for expert in suggestions["data"][:5]:  # Try top 5
                    expert_id = expert["expert_id"]
                    
                    # Validate assignment rules
                    validation = validate_assignment_rules_impl(
                        ticket_id, 
                        expert_id, 
                        base_url
                    )
                    
                    if validation["data"]["valid"]:
                        # Create assignment
                        reason = parse_reason_flags(expert)
                        assignment = create_assignment_impl(
                            ticket_id,
                            expert_id,
                            reason,
                            base_url
                        )
                        
                        if assignment.get("success"):
                            assignments.append({
                                "ticket_id": ticket_id,
                                "ticket_title": ticket["title"],
                                "expert_id": expert_id,
                                "expert_name": expert["name"],
                                "score": expert["score"],
                                "reason": reason
                            })
                            assigned = True
                            break
                
                if not assigned:
                    failed_assignments.append({
                        "ticket_id": ticket_id,
                        "reason": "No valid expert match found"
                    })
            
            except Exception as e:
                failed_assignments.append({
                    "ticket_id": ticket_id,
                    "reason": str(e)
                })
        
        # Return summary
        return envelope_success(
            data={
                "assignments": assignments,
                "failed_assignments": failed_assignments,
                "summary": {
                    "total_tickets_processed": len(tickets),
                    "successful_assignments": len(assignments),
                    "failed_assignments": len(failed_assignments),
                    "success_rate": f"{len(assignments)/len(tickets)*100:.1f}%"
                }
            },
            message=f"Auto-dispatch completed: {len(assignments)} successful, {len(failed_assignments)} failed"
        )
    except Exception as e:
        return envelope_error(str(e))

# MCP decorator wrapper
@mcp.tool()
def auto_dispatch_open_tickets(max_assignments: int = 10) -> dict:
    """Auto-assign open tickets to best experts (MCP interface)"""
    return auto_dispatch_open_tickets_impl(max_assignments)
```

**Helper Function: parse_reason_flags()**

```python
def parse_reason_flags(expert_suggestion: dict) -> str:
    """
    Parse expert suggestion flags into human-readable assignment reason.
    
    Flags from MatchingService:
    - primary_expertise_match: Primary skill matches ticket module
    - secondary_skills_match: Secondary skills cover requirements
    - availability_bonus: Expert is Available vs Busy
    - workload_bonus: Expert has low workload (<50%)
    - experience_bonus: Experience level appropriate
    """
    reasons = []
    
    if expert_suggestion.get("primary_expertise_match"):
        reasons.append("Primary expertise match")
    
    if expert_suggestion.get("secondary_skills_match"):
        reasons.append("Secondary skills match")
    
    if expert_suggestion.get("availability_bonus"):
        reasons.append("Available now")
    
    if expert_suggestion.get("workload_bonus"):
        reasons.append("Low workload")
    
    if expert_suggestion.get("experience_bonus"):
        reasons.append("Appropriate experience level")
    
    if not reasons:
        reasons.append("Best available match")
    
    return " | ".join(reasons)
```

**What It Does**:
1. Fetches up to `max_assignments` open tickets (sorted by priority)
2. For each ticket:
   - Gets expert suggestions from matching algorithm
   - Tries top 5 suggested experts in order
   - Validates each expert against business rules
   - Creates assignment for first valid expert
3. Tracks successful and failed assignments
4. Returns comprehensive summary

**Why This Matters**: Automates the entire dispatch workflow - the "one-click" solution for assigning multiple tickets at once.

**Calls These API Endpoints**:
- `GET /api/tickets` (with status=Open filter)
- `GET /api/tickets/{ticket_id}/suggest-experts` (for each ticket)
- Uses `validate_assignment_rules_impl()` (internal function)
- Uses `create_assignment_impl()` (internal function)

**Used By Test**: `scripts/test_mcp_tools.py` → `test_auto_dispatch()`

---

### 2.10 HTTP Client Utilities

**File**: `mcp_server/utils/http.py`

```python
import httpx
from typing import Any, Optional

def build_client() -> httpx.Client:
    """
    Build HTTP client with timeouts.
    
    Returns:
        Configured httpx.Client instance
    """
    return httpx.Client(timeout=30.0)

def api_get(url: str, params: Optional[dict] = None) -> dict:
    """
    Make GET request to API endpoint.
    
    Args:
        url: Full URL to request
        params: Optional query parameters
    
    Returns:
        Parsed JSON response
    
    Raises:
        httpx.HTTPStatusError: If response status >= 400
    """
    with build_client() as client:
        response = client.get(url, params=params)
        response.raise_for_status()  # Raise exception for 4xx/5xx
        return response.json()

def api_post(url: str, data: dict) -> dict:
    """
    Make POST request to API endpoint.
    
    Args:
        url: Full URL to request
        data: JSON payload to send
    
    Returns:
        Parsed JSON response
    
    Raises:
        httpx.HTTPStatusError: If response status >= 400
    """
    with build_client() as client:
        response = client.post(url, json=data)
        response.raise_for_status()
        return response.json()

def envelope_success(data: Any = None, message: str = "", **kwargs) -> dict:
    """
    Create standardized success response envelope.
    
    Args:
        data: Response data (can be list, dict, etc.)
        message: Success message
        **kwargs: Additional fields to include
    
    Returns:
        dict with 'success': True, 'data', 'message', and any kwargs
    """
    return {
        "success": True,
        "data": data,
        "message": message,
        **kwargs
    }

def envelope_error(message: str, **kwargs) -> dict:
    """
    Create standardized error response envelope.
    
    Args:
        message: Error message
        **kwargs: Additional error details
    
    Returns:
        dict with 'success': False, 'message', and any kwargs
    """
    return {
        "success": False,
        "message": message,
        **kwargs
    }
```

**Why These Utilities Matter**:
- **Consistent error handling**: All HTTP errors caught and handled uniformly
- **Timeout protection**: 30-second timeout prevents hanging requests
- **Envelope pattern**: All responses have predictable structure
- **Testability**: Easy to mock these functions in tests

---

## 3. Backend Business Logic Layer

### 3.1 Layer Overview

The backend is organized into distinct layers following clean architecture principles:

```
main.py (Entry Point)
    ↓
routers/ (HTTP Layer)
    ↓
services/ (Business Logic Layer)
    ↓
database.py (Data Access Layer)
    ↓
ticket_dispatcher.db (SQLite Database)
```

### 3.2 Database Layer

**File**: `database.py`

```python
import sqlite3
from typing import Any, Optional
from config import Config

class Database:
    """
    Database connection manager for SQLite.
    
    Provides context manager for automatic connection handling
    and utility methods for executing queries.
    """
    
    def __init__(self, db_path: str = Config.DATABASE_PATH):
        """Initialize database connection."""
        self.db_path = db_path
        self.connection: Optional[sqlite3.Connection] = None
    
    def __enter__(self):
        """Context manager entry - open connection."""
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row  # Return dict-like rows
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - close connection."""
        if self.connection:
            self.connection.close()
    
    def execute_query(self, query: str, params: tuple = ()) -> list:
        """
        Execute SELECT query and return all rows.
        
        Args:
            query: SQL SELECT statement
            params: Query parameters (prevents SQL injection)
        
        Returns:
            List of dict-like Row objects
        """
        cursor = self.connection.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()
    
    def execute_one(self, query: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        """
        Execute SELECT query and return single row.
        
        Args:
            query: SQL SELECT statement
            params: Query parameters
        
        Returns:
            Single Row object or None
        """
        cursor = self.connection.cursor()
        cursor.execute(query, params)
        return cursor.fetchone()
    
    def execute_update(self, query: str, params: tuple = ()) -> int:
        """
        Execute INSERT/UPDATE/DELETE query.
        
        Args:
            query: SQL modification statement
            params: Query parameters
        
        Returns:
            Number of rows affected
        """
        cursor = self.connection.cursor()
        cursor.execute(query, params)
        self.connection.commit()
        return cursor.rowcount
    
    def execute_insert(self, query: str, params: tuple = ()) -> int:
        """
        Execute INSERT query and return new row ID.
        
        Args:
            query: SQL INSERT statement
            params: Query parameters
        
        Returns:
            Last inserted row ID
        """
        cursor = self.connection.cursor()
        cursor.execute(query, params)
        self.connection.commit()
        return cursor.lastrowid
```

**Database Schema** (`schema.sql`):

```sql
-- Tickets table: Stores all support tickets
CREATE TABLE IF NOT EXISTS tickets (
    incident_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL,  -- Open, In Progress, Resolved, Closed
    priority TEXT NOT NULL,  -- Critical, High, Medium, Low
    module TEXT,
    category TEXT,
    complexity TEXT,  -- Low, Medium, High
    created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Experts table: Stores all support experts
CREATE TABLE IF NOT EXISTS experts (
    expert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    primary_expertise TEXT NOT NULL,
    secondary_skills TEXT,  -- JSON array stored as text
    experience_level TEXT NOT NULL,  -- Junior, Mid, Senior
    availability_status TEXT NOT NULL,  -- Available, Busy, Unavailable
    max_concurrent_tickets INTEGER DEFAULT 5,
    created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Assignments table: Links tickets to experts
CREATE TABLE IF NOT EXISTS ticket_assignments (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    expert_id INTEGER NOT NULL,
    assigned_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    unassigned_date TIMESTAMP,
    assignment_reason TEXT,
    FOREIGN KEY (ticket_id) REFERENCES tickets(incident_id),
    FOREIGN KEY (expert_id) REFERENCES experts(expert_id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_priority ON tickets(priority);
CREATE INDEX IF NOT EXISTS idx_experts_availability ON experts(availability_status);
CREATE INDEX IF NOT EXISTS idx_assignments_ticket ON ticket_assignments(ticket_id);
CREATE INDEX IF NOT EXISTS idx_assignments_expert ON ticket_assignments(expert_id);
```

**Key Design Decisions**:
1. **Row Factory**: Returns dict-like objects instead of tuples for easier access
2. **Context Manager**: Ensures connections are always closed properly
3. **Parameterized Queries**: Prevents SQL injection vulnerabilities
4. **Separate Methods**: Different methods for SELECT, INSERT, UPDATE operations

---

### 3.3 Service Layer: AssignmentService

**File**: `services/assignment_service.py`

**Purpose**: Manages ticket-to-expert assignments with validation and business rules.

```python
from database import Database
from typing import Optional, List, Dict, Any
from datetime import datetime

class AssignmentService:
    """Service for managing ticket assignments."""
    
    @staticmethod
    def create_assignment(
        ticket_id: str,
        expert_id: int,
        assignment_reason: str
    ) -> Dict[str, Any]:
        """
        Create new assignment with validation.
        
        Validation steps:
        1. Verify ticket exists
        2. Verify expert exists
        3. Check expert availability
        4. Check expert capacity
        5. Create assignment record
        6. Update expert's availability if needed
        
        Args:
            ticket_id: Ticket to assign
            expert_id: Expert to assign to
            assignment_reason: Why this expert was chosen
        
        Returns:
            dict with created assignment details
        
        Raises:
            ValueError: If validation fails
        """
        with Database() as db:
            # 1. Verify ticket exists
            ticket = db.execute_one(
                "SELECT * FROM tickets WHERE incident_id = ?",
                (ticket_id,)
            )
            if not ticket:
                raise ValueError(f"Ticket {ticket_id} not found")
            
            # 2. Verify expert exists
            expert = db.execute_one(
                "SELECT * FROM experts WHERE expert_id = ?",
                (expert_id,)
            )
            if not expert:
                raise ValueError(f"Expert {expert_id} not found")
            
            # 3. Check availability
            if expert["availability_status"] == "Unavailable":
                raise ValueError(f"Expert {expert['name']} is unavailable")
            
            # 4. Check capacity
            current_assignments = db.execute_one(
                """
                SELECT COUNT(*) as count 
                FROM ticket_assignments 
                WHERE expert_id = ? AND unassigned_date IS NULL
                """,
                (expert_id,)
            )
            current_count = current_assignments["count"]
            max_count = expert["max_concurrent_tickets"]
            
            if current_count >= max_count:
                raise ValueError(
                    f"Expert {expert['name']} at capacity "
                    f"({current_count}/{max_count})"
                )
            
            # 5. Create assignment
            assignment_id = db.execute_insert(
                """
                INSERT INTO ticket_assignments 
                (ticket_id, expert_id, assignment_reason)
                VALUES (?, ?, ?)
                """,
                (ticket_id, expert_id, assignment_reason)
            )
            
            # 6. Update expert availability if now at capacity
            new_count = current_count + 1
            if new_count >= max_count:
                db.execute_update(
                    "UPDATE experts SET availability_status = 'Busy' WHERE expert_id = ?",
                    (expert_id,)
                )
            
            # Return created assignment
            return {
                "assignment_id": assignment_id,
                "ticket_id": ticket_id,
                "expert_id": expert_id,
                "expert_name": expert["name"],
                "assigned_date": datetime.now().isoformat(),
                "assignment_reason": assignment_reason
            }
    
    @staticmethod
    def get_all_assignments(
        status: Optional[str] = None,
        expert_id: Optional[int] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get assignments with filtering and pagination.
        
        Args:
            status: Filter by assignment status (active/completed)
            expert_id: Filter by expert ID
            limit: Max results per page
            offset: Pagination offset
        
        Returns:
            dict with 'data' (assignments) and 'total_count'
        """
        with Database() as db:
            # Build query dynamically
            conditions = []
            params = []
            
            if status == "active":
                conditions.append("ta.unassigned_date IS NULL")
            elif status == "completed":
                conditions.append("ta.unassigned_date IS NOT NULL")
            
            if expert_id:
                conditions.append("ta.expert_id = ?")
                params.append(expert_id)
            
            where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            
            # Get total count
            count_query = f"""
                SELECT COUNT(*) as count
                FROM ticket_assignments ta
                {where_clause}
            """
            total_count = db.execute_one(count_query, tuple(params))["count"]
            
            # Get paginated results with joins
            params.extend([limit, offset])
            data_query = f"""
                SELECT 
                    ta.*,
                    t.title as ticket_title,
                    t.priority as ticket_priority,
                    e.name as expert_name
                FROM ticket_assignments ta
                JOIN tickets t ON ta.ticket_id = t.incident_id
                JOIN experts e ON ta.expert_id = e.expert_id
                {where_clause}
                ORDER BY ta.assigned_date DESC
                LIMIT ? OFFSET ?
            """
            assignments = db.execute_query(data_query, tuple(params))
            
            return {
                "data": [dict(row) for row in assignments],
                "total_count": total_count
            }
    
    @staticmethod
    def unassign_ticket(assignment_id: int) -> Dict[str, Any]:
        """
        Unassign ticket from expert.
        
        Sets unassigned_date and updates expert availability.
        
        Args:
            assignment_id: Assignment to remove
        
        Returns:
            dict with updated assignment
        
        Raises:
            ValueError: If assignment not found or already unassigned
        """
        with Database() as db:
            # Get assignment
            assignment = db.execute_one(
                "SELECT * FROM ticket_assignments WHERE assignment_id = ?",
                (assignment_id,)
            )
            if not assignment:
                raise ValueError(f"Assignment {assignment_id} not found")
            
            if assignment["unassigned_date"]:
                raise ValueError("Assignment already unassigned")
            
            # Unassign
            db.execute_update(
                """
                UPDATE ticket_assignments 
                SET unassigned_date = CURRENT_TIMESTAMP
                WHERE assignment_id = ?
                """,
                (assignment_id,)
            )
            
            # Update expert availability
            expert_id = assignment["expert_id"]
            current_count = db.execute_one(
                """
                SELECT COUNT(*) as count
                FROM ticket_assignments
                WHERE expert_id = ? AND unassigned_date IS NULL
                """,
                (expert_id,)
            )["count"]
            
            expert = db.execute_one(
                "SELECT max_concurrent_tickets FROM experts WHERE expert_id = ?",
                (expert_id,)
            )
            
            # If now below capacity, make available
            if current_count < expert["max_concurrent_tickets"]:
                db.execute_update(
                    "UPDATE experts SET availability_status = 'Available' WHERE expert_id = ?",
                    (expert_id,)
                )
            
            return {
                "assignment_id": assignment_id,
                "unassigned_date": datetime.now().isoformat()
            }
```

**Key Methods**:
1. **create_assignment()**: Validates and creates new assignment
2. **get_all_assignments()**: Retrieves assignments with filtering
3. **unassign_ticket()**: Removes assignment and updates availability

**Business Rules Enforced**:
- ✅ Ticket and expert must exist
- ✅ Expert must not be Unavailable
- ✅ Expert must have capacity
- ✅ Auto-updates expert status when capacity reached

---

### 3.4 Service Layer: ExpertService

**File**: `services/expert_service.py`

**Purpose**: Manages expert data, availability, and workload tracking.

```python
from database import Database
from typing import Optional, List, Dict, Any
import json

class ExpertService:
    """Service for managing experts."""
    
    @staticmethod
    def get_all_experts(
        availability_status: Optional[str] = None,
        primary_expertise: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get experts with filtering and pagination.
        
        Args:
            availability_status: Filter by availability
            primary_expertise: Filter by primary expertise area
            limit: Max results per page
            offset: Pagination offset
        
        Returns:
            dict with 'data' (experts) and 'total_count'
        """
        with Database() as db:
            # Build dynamic query
            conditions = []
            params = []
            
            if availability_status:
                conditions.append("availability_status = ?")
                params.append(availability_status)
            
            if primary_expertise:
                conditions.append("primary_expertise = ?")
                params.append(primary_expertise)
            
            where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            
            # Get total count
            count_query = f"SELECT COUNT(*) as count FROM experts {where_clause}"
            total_count = db.execute_one(count_query, tuple(params))["count"]
            
            # Get paginated experts with workload
            params.extend([limit, offset])
            data_query = f"""
                SELECT 
                    e.*,
                    COUNT(ta.assignment_id) as current_tickets
                FROM experts e
                LEFT JOIN ticket_assignments ta ON e.expert_id = ta.expert_id
                    AND ta.unassigned_date IS NULL
                {where_clause}
                GROUP BY e.expert_id
                ORDER BY e.name
                LIMIT ? OFFSET ?
            """
            experts = db.execute_query(data_query, tuple(params))
            
            # Parse JSON fields
            result = []
            for expert in experts:
                expert_dict = dict(expert)
                # Parse secondary_skills from JSON string
                if expert_dict.get("secondary_skills"):
                    try:
                        expert_dict["secondary_skills"] = json.loads(
                            expert_dict["secondary_skills"]
                        )
                    except json.JSONDecodeError:
                        expert_dict["secondary_skills"] = []
                else:
                    expert_dict["secondary_skills"] = []
                result.append(expert_dict)
            
            return {
                "data": result,
                "total_count": total_count
            }
    
    @staticmethod
    def get_expert_workload(expert_id: int) -> Dict[str, Any]:
        """
        Get expert's current workload statistics.
        
        Args:
            expert_id: Expert to check
        
        Returns:
            dict with current_tickets, max_tickets, utilization_percentage
        """
        with Database() as db:
            # Get expert
            expert = db.execute_one(
                "SELECT * FROM experts WHERE expert_id = ?",
                (expert_id,)
            )
            if not expert:
                raise ValueError(f"Expert {expert_id} not found")
            
            # Get current assignments
            current = db.execute_one(
                """
                SELECT COUNT(*) as count
                FROM ticket_assignments
                WHERE expert_id = ? AND unassigned_date IS NULL
                """,
                (expert_id,)
            )
            
            current_tickets = current["count"]
            max_tickets = expert["max_concurrent_tickets"]
            utilization = (current_tickets / max_tickets * 100) if max_tickets > 0 else 0
            
            return {
                "expert_id": expert_id,
                "expert_name": expert["name"],
                "current_tickets": current_tickets,
                "max_concurrent_tickets": max_tickets,
                "utilization_percentage": round(utilization, 2)
            }
```

**Key Methods**:
1. **get_all_experts()**: Retrieves experts with filtering and workload
2. **get_expert_workload()**: Calculates utilization percentage
3. **get_expert_assigned_tickets()**: Lists all active tickets for an expert

**Data Transformations**:
- Parses `secondary_skills` from JSON string to list
- Joins with `ticket_assignments` to calculate workload
- Calculates utilization percentage

---

### 3.5 Service Layer: TicketService

**File**: `services/ticket_service.py`

**Purpose**: Manages ticket CRUD operations and assignment status.

```python
from database import Database
from typing import Optional, Dict, Any

class TicketService:
    """Service for managing tickets."""
    
    @staticmethod
    def get_all_tickets(
        status: Optional[str] = None,
        priority: Optional[str] = None,
        module: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get tickets with filtering and pagination.
        
        Args:
            status: Filter by ticket status
            priority: Filter by priority level
            module: Filter by module/area
            limit: Max results per page
            offset: Pagination offset
        
        Returns:
            dict with 'data' (tickets) and 'total_count'
        """
        with Database() as db:
            # Build dynamic query
            conditions = []
            params = []
            
            if status:
                conditions.append("status = ?")
                params.append(status)
            
            if priority:
                conditions.append("priority = ?")
                params.append(priority)
            
            if module:
                conditions.append("module = ?")
                params.append(module)
            
            where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            
            # Get total count
            count_query = f"SELECT COUNT(*) as count FROM tickets {where_clause}"
            total_count = db.execute_one(count_query, tuple(params))["count"]
            
            # Get paginated tickets
            params.extend([limit, offset])
            data_query = f"""
                SELECT * FROM tickets
                {where_clause}
                ORDER BY 
                    CASE priority
                        WHEN 'Critical' THEN 1
                        WHEN 'High' THEN 2
                        WHEN 'Medium' THEN 3
                        WHEN 'Low' THEN 4
                    END,
                    created_date DESC
                LIMIT ? OFFSET ?
            """
            tickets = db.execute_query(data_query, tuple(params))
            
            return {
                "data": [dict(row) for row in tickets],
                "total_count": total_count
            }
    
    @staticmethod
    def get_ticket_by_id(ticket_id: str) -> Dict[str, Any]:
        """
        Get single ticket with assignment status.
        
        Args:
            ticket_id: Ticket to retrieve
        
        Returns:
            dict with ticket details and current assignment
        
        Raises:
            ValueError: If ticket not found
        """
        with Database() as db:
            ticket = db.execute_one(
                "SELECT * FROM tickets WHERE incident_id = ?",
                (ticket_id,)
            )
            if not ticket:
                raise ValueError(f"Ticket {ticket_id} not found")
            
            # Get current assignment
            assignment = db.execute_one(
                """
                SELECT ta.*, e.name as expert_name
                FROM ticket_assignments ta
                JOIN experts e ON ta.expert_id = e.expert_id
                WHERE ta.ticket_id = ? AND ta.unassigned_date IS NULL
                ORDER BY ta.assigned_date DESC
                LIMIT 1
                """,
                (ticket_id,)
            )
            
            result = dict(ticket)
            result["current_assignment"] = dict(assignment) if assignment else None
            
            return result
```

**Key Features**:
- **Priority Sorting**: Orders tickets by priority (Critical → High → Medium → Low)
- **Dynamic Filtering**: Builds WHERE clause based on provided filters
- **Assignment Enrichment**: Includes current assignment when fetching ticket details

---

### 3.6 Service Layer: MatchingService

**File**: `services/matching_service.py`

**Purpose**: Implements intelligent expert-to-ticket matching algorithm.

```python
from database import Database
from typing import List, Dict, Any
import json

class MatchingService:
    """Service for matching tickets to experts."""
    
    @staticmethod
    def suggest_experts(ticket_id: str) -> List[Dict[str, Any]]:
        """
        Suggest best experts for a ticket using scoring algorithm.
        
        Scoring Algorithm:
        - Primary expertise match: +50 points
        - Secondary skills match: +20 points per skill
        - Availability: Available +30, Busy +10, Unavailable +0
        - Workload: <50% +20, 50-80% +10, >80% +0
        - Experience: Senior +15, Mid +10, Junior +5
        
        Args:
            ticket_id: Ticket to match
        
        Returns:
            List of experts sorted by score (highest first)
        
        Raises:
            ValueError: If ticket not found
        """
        with Database() as db:
            # Get ticket
            ticket = db.execute_one(
                "SELECT * FROM tickets WHERE incident_id = ?",
                (ticket_id,)
            )
            if not ticket:
                raise ValueError(f"Ticket {ticket_id} not found")
            
            # Get all experts with workload
            experts = db.execute_query("""
                SELECT 
                    e.*,
                    COUNT(ta.assignment_id) as current_tickets,
                    CAST(COUNT(ta.assignment_id) AS FLOAT) / 
                        e.max_concurrent_tickets * 100 as workload_percentage
                FROM experts e
                LEFT JOIN ticket_assignments ta ON e.expert_id = ta.expert_id
                    AND ta.unassigned_date IS NULL
                GROUP BY e.expert_id
            """)
            
            # Score each expert
            scored_experts = []
            for expert in experts:
                score = 0
                flags = {}
                
                # Parse secondary skills
                secondary_skills = []
                if expert["secondary_skills"]:
                    try:
                        secondary_skills = json.loads(expert["secondary_skills"])
                    except json.JSONDecodeError:
                        secondary_skills = []
                
                # 1. Primary expertise match (+50)
                if expert["primary_expertise"] == ticket["module"]:
                    score += 50
                    flags["primary_expertise_match"] = True
                
                # 2. Secondary skills match (+20 per skill)
                matching_skills = [
                    skill for skill in secondary_skills
                    if skill in [ticket["module"], ticket["category"]]
                ]
                if matching_skills:
                    score += len(matching_skills) * 20
                    flags["secondary_skills_match"] = True
                
                # 3. Availability bonus (+30 Available, +10 Busy)
                if expert["availability_status"] == "Available":
                    score += 30
                    flags["availability_bonus"] = True
                elif expert["availability_status"] == "Busy":
                    score += 10
                
                # 4. Workload bonus (+20 <50%, +10 50-80%)
                workload = expert["workload_percentage"] or 0
                if workload < 50:
                    score += 20
                    flags["workload_bonus"] = True
                elif workload < 80:
                    score += 10
                
                # 5. Experience level bonus (+15 Senior, +10 Mid, +5 Junior)
                if expert["experience_level"] == "Senior":
                    score += 15
                    flags["experience_bonus"] = True
                elif expert["experience_level"] == "Mid":
                    score += 10
                    flags["experience_bonus"] = True
                elif expert["experience_level"] == "Junior":
                    score += 5
                
                # Add to results
                scored_experts.append({
                    "expert_id": expert["expert_id"],
                    "name": expert["name"],
                    "primary_expertise": expert["primary_expertise"],
                    "secondary_skills": secondary_skills,
                    "experience_level": expert["experience_level"],
                    "availability_status": expert["availability_status"],
                    "current_tickets": expert["current_tickets"],
                    "max_concurrent_tickets": expert["max_concurrent_tickets"],
                    "workload_percentage": round(workload, 2),
                    "score": score,
                    **flags  # Include scoring flags
                })
            
            # Sort by score (highest first)
            scored_experts.sort(key=lambda x: x["score"], reverse=True)
            
            return scored_experts
```

**Scoring Breakdown Example**:

For a ticket with:
- Module: "Financial Accounting (FI)"
- Category: "Invoice Processing"
- Priority: "Critical"
- Complexity: "Medium"

Expert A (Senior, Available, 2/5 tickets):
- Primary expertise = "Financial Accounting (FI)": +50
- Availability = "Available": +30
- Workload = 40%: +20
- Experience = "Senior": +15
- **Total Score: 115**

Expert B (Mid, Busy, 4/5 tickets):
- Secondary skills include "Financial Accounting (FI)": +20
- Availability = "Busy": +10
- Workload = 80%: +0
- Experience = "Mid": +10
- **Total Score: 40**

Result: Expert A is recommended (115 > 40)

---

### 3.7 Router Layer: Tickets Router

**File**: `routers/tickets.py`

**Purpose**: HTTP endpoints for ticket operations.

```python
from fastapi import APIRouter, HTTPException, Query
from services.ticket_service import TicketService
from services.matching_service import MatchingService

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])

@router.get("/")
def get_tickets(
    status: str = Query(None),
    priority: str = Query(None),
    module: str = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    """
    Get all tickets with optional filtering.
    
    Query Parameters:
    - status: Filter by ticket status (Open, In Progress, etc.)
    - priority: Filter by priority (Critical, High, Medium, Low)
    - module: Filter by module/area
    - limit: Max results per page (1-100, default 50)
    - offset: Pagination offset (default 0)
    
    Returns:
        200: {"success": true, "data": [...], "total_count": 123}
    """
    try:
        result = TicketService.get_all_tickets(
            status=status,
            priority=priority,
            module=module,
            limit=limit,
            offset=offset
        )
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{ticket_id}")
def get_ticket(ticket_id: str):
    """
    Get specific ticket details.
    
    Path Parameters:
    - ticket_id: Ticket incident ID
    
    Returns:
        200: {"success": true, "data": {...}}
        404: {"detail": "Ticket not found"}
    """
    try:
        ticket = TicketService.get_ticket_by_id(ticket_id)
        return {"success": True, "data": ticket}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{ticket_id}/suggest-experts")
def suggest_experts(ticket_id: str):
    """
    Get expert suggestions for a ticket (Smart Matching).
    
    This endpoint calls MatchingService.suggest_experts() which
    scores all experts based on skills, availability, and workload.
    
    Path Parameters:
    - ticket_id: Ticket to match
    
    Returns:
        200: {"success": true, "data": [expert list sorted by score]}
        404: {"detail": "Ticket not found"}
    """
    try:
        suggestions = MatchingService.suggest_experts(ticket_id)
        return {"success": True, "data": suggestions}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

**Endpoint Summary**:

| Method | Endpoint | Service | Purpose |
|--------|----------|---------|---------|
| GET | `/api/tickets` | TicketService | List tickets with filters |
| GET | `/api/tickets/{id}` | TicketService | Get ticket details |
| POST | `/api/tickets` | TicketService | Create new ticket |
| PUT | `/api/tickets/{id}` | TicketService | Update ticket |
| DELETE | `/api/tickets/{id}` | TicketService | Delete ticket |
| GET | `/api/tickets/{id}/assignments` | TicketService | Get assignment history |
| POST | `/api/tickets/{id}/assign` | TicketService | Assign ticket to expert |
| POST | `/api/tickets/{id}/unassign` | TicketService | Unassign ticket |
| GET | `/api/tickets/{id}/suggest-experts` | MatchingService | Get expert suggestions |
| GET | `/api/tickets/{id}/matching-stats` | MatchingService | Get matching statistics |

---

### 3.8 Router Layer: Experts Router

**File**: `routers/experts.py`

**Purpose**: HTTP endpoints for expert management.

```python
from fastapi import APIRouter, HTTPException, Query
from services.expert_service import ExpertService

router = APIRouter(prefix="/api/experts", tags=["Experts"])

@router.get("/")
def get_experts(
    availability: str = Query(None),
    expertise: str = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    """
    Get all experts with optional filtering.
    
    Query Parameters:
    - availability: Filter by status (Available, Busy, Unavailable)
    - expertise: Filter by primary expertise area
    - limit: Max results per page
    - offset: Pagination offset
    
    Returns:
        200: {"success": true, "data": [...], "total_count": 45}
    """
    try:
        result = ExpertService.get_all_experts(
            availability_status=availability,
            primary_expertise=expertise,
            limit=limit,
            offset=offset
        )
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{expert_id}")
def get_expert(expert_id: int):
    """
    Get specific expert details.
    
    Path Parameters:
    - expert_id: Expert ID
    
    Returns:
        200: {"success": true, "data": {...}}
        404: {"detail": "Expert not found"}
    """
    try:
        expert = ExpertService.get_expert_by_id(expert_id)
        return {"success": True, "data": expert}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{expert_id}/workload")
def get_expert_workload(expert_id: int):
    """
    Get expert's current workload statistics.
    
    Path Parameters:
    - expert_id: Expert ID
    
    Returns:
        200: {
            "success": true,
            "data": {
                "current_tickets": 3,
                "max_concurrent_tickets": 5,
                "utilization_percentage": 60.0
            }
        }
    """
    try:
        workload = ExpertService.get_expert_workload(expert_id)
        return {"success": True, "data": workload}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

**Endpoint Summary**:

| Method | Endpoint | Service | Purpose |
|--------|----------|---------|---------|
| GET | `/api/experts` | ExpertService | List experts with filters |
| POST | `/api/experts` | ExpertService | Create new expert |
| GET | `/api/experts/{id}` | ExpertService | Get expert details |
| PUT | `/api/experts/{id}` | ExpertService | Update expert |
| DELETE | `/api/experts/{id}` | ExpertService | Delete expert |
| GET | `/api/experts/{id}/workload` | ExpertService | Get workload stats |
| GET | `/api/experts/{id}/tickets` | ExpertService | Get assigned tickets |

---

### 3.9 Router Layer: Assignments Router

**File**: `routers/assignments.py`

**Purpose**: HTTP endpoints for assignment operations.

```python
from fastapi import APIRouter, HTTPException, Query
from services.assignment_service import AssignmentService
from pydantic import BaseModel

router = APIRouter(prefix="/api/assignments", tags=["Assignments"])

class CreateAssignmentRequest(BaseModel):
    ticket_id: str
    expert_id: int
    assignment_reason: str

@router.post("/")
def create_assignment(request: CreateAssignmentRequest):
    """
    Create new ticket assignment.
    
    Request Body:
    {
        "ticket_id": "INC001",
        "expert_id": 5,
        "assignment_reason": "Primary expertise match | Available now"
    }
    
    Returns:
        201: {"success": true, "data": {...}}
        400: {"detail": "Validation error message"}
    """
    try:
        assignment = AssignmentService.create_assignment(
            ticket_id=request.ticket_id,
            expert_id=request.expert_id,
            assignment_reason=request.assignment_reason
        )
        return {"success": True, "data": assignment}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/")
def get_assignments(
    status: str = Query(None),
    expert_id: int = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    """
    Get all assignments with optional filtering.
    
    Query Parameters:
    - status: Filter by status (active, completed)
    - expert_id: Filter by expert ID
    - limit: Max results per page
    - offset: Pagination offset
    
    Returns:
        200: {"success": true, "data": [...], "total_count": 78}
    """
    try:
        result = AssignmentService.get_all_assignments(
            status=status,
            expert_id=expert_id,
            limit=limit,
            offset=offset
        )
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/{assignment_id}/unassign")
def unassign_ticket(assignment_id: int):
    """
    Unassign ticket from expert.
    
    Path Parameters:
    - assignment_id: Assignment to remove
    
    Returns:
        200: {"success": true, "data": {...}}
        400: {"detail": "Assignment already unassigned"}
        404: {"detail": "Assignment not found"}
    """
    try:
        result = AssignmentService.unassign_ticket(assignment_id)
        return {"success": True, "data": result}
    except ValueError as e:
        status_code = 404 if "not found" in str(e).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

**Endpoint Summary**:

| Method | Endpoint | Service | Purpose |
|--------|----------|---------|---------|
| GET | `/api/assignments` | AssignmentService | List assignments with filters |
| POST | `/api/assignments` | AssignmentService | Create assignment |
| GET | `/api/assignments/{id}` | AssignmentService | Get assignment details |
| PUT | `/api/assignments/{id}` | AssignmentService | Update assignment |
| POST | `/api/assignments/{id}/unassign` | AssignmentService | Unassign ticket |
| POST | `/api/assignments/{id}/reassign` | AssignmentService | Reassign to new expert |

---

### 3.10 Router Layer: Dashboard Router

**File**: `routers/dashboard.py`

**Purpose**: Aggregate statistics and analytics.

```python
from fastapi import APIRouter
from database import Database

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("/stats")
def get_dashboard_stats():
    """
    Get comprehensive dashboard statistics.
    
    Returns statistics for:
    - Ticket counts by status (Open, In Progress, Resolved, Closed)
    - Ticket counts by priority (Critical, High, Medium, Low)
    - Expert availability (Available, Busy, Unavailable)
    - Assignment statistics (Total, Active)
    - Ticket distribution by module
    - Expert utilization (top 10 most loaded experts)
    
    Returns:
        200: {
            "total_tickets": 150,
            "open_tickets": 45,
            "total_experts": 25,
            "available_experts": 18,
            "tickets_by_priority": {"Critical": 5, "High": 12, ...},
            "expert_utilization": [...]
        }
    """
    db = Database()
    
    # Ticket statistics
    ticket_stats = db.execute_one("""
        SELECT 
            COUNT(*) as total_tickets,
            SUM(CASE WHEN status = 'Open' THEN 1 ELSE 0 END) as open_tickets,
            SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END) as in_progress_tickets,
            SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) as resolved_tickets,
            SUM(CASE WHEN status = 'Closed' THEN 1 ELSE 0 END) as closed_tickets,
            SUM(CASE WHEN priority = 'Critical' THEN 1 ELSE 0 END) as critical_tickets,
            SUM(CASE WHEN priority = 'High' THEN 1 ELSE 0 END) as high_priority_tickets
        FROM tickets
    """)
    
    # Expert statistics
    expert_stats = db.execute_one("""
        SELECT 
            COUNT(*) as total_experts,
            SUM(CASE WHEN availability_status = 'Available' THEN 1 ELSE 0 END) as available_experts,
            SUM(CASE WHEN availability_status = 'Busy' THEN 1 ELSE 0 END) as busy_experts,
            SUM(CASE WHEN availability_status = 'Unavailable' THEN 1 ELSE 0 END) as on_leave_experts
        FROM experts
    """)
    
    # Expert utilization (top 10 most loaded)
    expert_utilization = db.execute_query("""
        SELECT 
            e.name,
            e.primary_expertise,
            COUNT(ta.assignment_id) as assigned_tickets,
            e.max_concurrent_tickets,
            CAST(COUNT(ta.assignment_id) AS FLOAT) / e.max_concurrent_tickets * 100 as utilization
        FROM experts e
        LEFT JOIN ticket_assignments ta ON e.expert_id = ta.expert_id 
            AND ta.unassigned_date IS NULL
        GROUP BY e.expert_id
        ORDER BY utilization DESC
        LIMIT 10
    """)
    
    return {
        "total_tickets": ticket_stats["total_tickets"],
        "open_tickets": ticket_stats["open_tickets"],
        # ... (full statistics object)
        "expert_utilization": [
            {
                "name": row["name"],
                "primary_expertise": row["primary_expertise"],
                "assigned_tickets": row["assigned_tickets"],
                "max_concurrent_tickets": row["max_concurrent_tickets"],
                "utilization_percentage": round(row["utilization"], 2)
            }
            for row in expert_utilization
        ]
    }
```

**What This Provides**:
- Real-time system statistics
- Ticket distribution analysis
- Expert workload monitoring
- Identifies bottlenecks (overloaded experts)

---

### 3.11 Application Entry Point

**File**: `main.py`

**Purpose**: Initialize and configure the FastAPI application.

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import uvicorn
from config import Config
from routers import tickets, experts, assignments, dashboard

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan events for startup and shutdown.
    
    Startup:
    - Print database path
    - Print API documentation URLs
    
    Shutdown:
    - Clean up resources
    """
    print("🚀 Starting Ticket Dispatcher API...")
    print(f"📊 Database: {Config.DATABASE_PATH}")
    print(f"📝 API Docs: http://localhost:8000/docs")
    yield
    print("👋 Shutting down Ticket Dispatcher API...")

# Create FastAPI app
app = FastAPI(
    title=Config.API_TITLE,
    version=Config.API_VERSION,
    description=Config.API_DESCRIPTION,
    lifespan=lifespan,
    docs_url="/docs",  # Swagger UI
    redoc_url="/redoc",  # ReDoc
    openapi_url="/openapi.json"  # OpenAPI schema
)

# Configure CORS (allow frontend to call API)
app.add_middleware(
    CORSMiddleware,
    allow_origins=Config.CORS_ORIGINS,  # e.g., ["http://localhost:3000"]
    allow_credentials=True,
    allow_methods=["*"],  # Allow all HTTP methods
    allow_headers=["*"],  # Allow all headers
)

# Include routers
app.include_router(tickets.router)
app.include_router(experts.router)
app.include_router(assignments.router)
app.include_router(dashboard.router)

@app.get("/")
def root():
    """Root endpoint with API information."""
    return {
        "service": Config.API_TITLE,
        "version": Config.API_VERSION,
        "documentation": {
            "swagger_ui": "/docs",
            "redoc": "/redoc"
        },
        "endpoints": {
            "tickets": "/api/tickets",
            "experts": "/api/experts",
            "assignments": "/api/assignments",
            "dashboard": "/api/dashboard"
        }
    }

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",  # Accept connections from any IP
        port=8000,
        reload=True,  # Auto-reload on code changes
        log_level="info"
    )
```

**Key Features**:
- **Auto-generated docs**: Swagger UI at `/docs`, ReDoc at `/redoc`
- **CORS enabled**: Allows frontend applications to call the API
- **Lifespan events**: Startup/shutdown hooks for initialization
- **Router registration**: All endpoints automatically included

---

## 4. Testing Strategy

### 4.1 Two Testing Approaches

We have implemented two complementary testing strategies:

```
┌─────────────────────────────────────────────────────────┐
│  Approach 1: Direct Function Testing                   │
│  (scripts/test_mcp_tools.py)                           │
│                                                         │
│  Tests *_impl functions directly                       │
│  ✅ Fast execution (no HTTP overhead)                  │
│  ✅ Tests core business logic                          │
│  ✅ Easy to debug                                      │
│  ⚠️  Bypasses HTTP layer                              │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Approach 2: Full Stack Testing                        │
│  (scripts/test_rest_api.py)                            │
│                                                         │
│  Tests via HTTP calls to REST API                      │
│  ✅ Tests full stack (HTTP → Router → Service → DB)   │
│  ✅ Validates API contracts                            │
│  ✅ Tests real-world usage                             │
│  ⚠️  Slower (HTTP overhead)                           │
│  ⚠️  Requires API server running                      │
└─────────────────────────────────────────────────────────┘
```

**When to Use Each**:
- **Approach 1**: Unit testing, TDD, debugging specific logic
- **Approach 2**: Integration testing, E2E validation, deployment verification

---

### 4.2 Test Approach 1: MCP Function Tests

**File**: `scripts/test_mcp_tools.py`

**Purpose**: Test MCP core business logic by directly calling `*_impl` functions.

```python
#!/usr/bin/env python3
"""
Test MCP tools by directly calling their implementation functions.

This approach tests the core business logic without requiring
the MCP server to be running. It imports *_impl functions directly.
"""

import sys
import os

# Add mcp_server to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from mcp_server.server import (
    list_open_tickets_impl,
    list_available_experts_impl,
    match_ticket_to_expert_impl,
    validate_assignment_rules_impl,
    auto_dispatch_open_tickets_impl
)

def test_list_open_tickets():
    """
    Test 1: List open tickets.
    
    What this tests:
    - GET /api/tickets endpoint via api_get()
    - Filtering by status="Open"
    - Response envelope structure
    """
    print("\n" + "="*60)
    print("TEST 1: List Open Tickets")
    print("="*60)
    
    # Call implementation function directly
    result = list_open_tickets_impl(
        status="Open",
        priority=None,
        base_url="http://localhost:8000/api"
    )
    
    # Validate response structure
    assert result["success"] is True, "Request should succeed"
    assert "data" in result, "Should have 'data' key"
    assert "total_count" in result, "Should have 'total_count' key"
    
    # Print results
    print(f"✅ Found {result['total_count']} open tickets")
    
    if result['data']:
        print("\nFirst ticket:")
        ticket = result['data'][0]
        print(f"  ID: {ticket['incident_id']}")
        print(f"  Title: {ticket['title']}")
        print(f"  Priority: {ticket['priority']}")
        print(f"  Module: {ticket['module']}")
    
    return result

def test_list_available_experts():
    """
    Test 2: List available experts.
    
    What this tests:
    - GET /api/experts endpoint via api_get()
    - Filtering by availability="Available"
    - Expert data structure with workload
    """
    print("\n" + "="*60)
    print("TEST 2: List Available Experts")
    print("="*60)
    
    result = list_available_experts_impl(
        availability="Available",
        expertise=None,
        base_url="http://localhost:8000/api"
    )
    
    assert result["success"] is True
    assert "data" in result
    
    print(f"✅ Found {result['total_count']} available experts")
    
    if result['data']:
        print("\nFirst expert:")
        expert = result['data'][0]
        print(f"  ID: {expert['expert_id']}")
        print(f"  Name: {expert['name']}")
        print(f"  Primary Expertise: {expert['primary_expertise']}")
        print(f"  Workload: {expert.get('current_tickets', 0)}/{expert['max_concurrent_tickets']}")
    
    return result

def test_match_ticket_to_expert():
    """
    Test 3: Match ticket to expert using smart algorithm.
    
    What this tests:
    - GET /api/tickets/{id} endpoint
    - GET /api/tickets/{id}/suggest-experts endpoint
    - MatchingService.suggest_experts() scoring algorithm
    - Expert ranking by score
    """
    print("\n" + "="*60)
    print("TEST 3: Match Ticket to Expert")
    print("="*60)
    
    # First get an open ticket
    tickets_result = list_open_tickets_impl(base_url="http://localhost:8000/api")
    
    if not tickets_result['data']:
        print("⚠️  No open tickets found")
        return None
    
    ticket_id = tickets_result['data'][0]['incident_id']
    print(f"Testing with ticket: {ticket_id}")
    
    # Get expert suggestions
    result = match_ticket_to_expert_impl(
        ticket_id=ticket_id,
        base_url="http://localhost:8000/api"
    )
    
    assert result["success"] is True
    assert "data" in result
    
    ticket = result['data']['ticket']
    suggestions = result['data']['suggested_experts']
    
    print(f"\nTicket: {ticket['title']}")
    print(f"Module: {ticket['module']}, Category: {ticket['category']}")
    print(f"Priority: {ticket['priority']}, Complexity: {ticket['complexity']}")
    
    print(f"\n✅ Found {len(suggestions)} expert suggestions")
    print("\nTop 3 matches:")
    for i, expert in enumerate(suggestions[:3], 1):
        print(f"\n  {i}. {expert['name']} (Score: {expert['score']})")
        print(f"     Primary: {expert['primary_expertise']}")
        print(f"     Experience: {expert['experience_level']}")
        print(f"     Availability: {expert['availability_status']}")
        print(f"     Workload: {expert['current_tickets']}/{expert['max_concurrent_tickets']} ({expert['workload_percentage']}%)")
        
        # Show scoring factors
        factors = []
        if expert.get('primary_expertise_match'):
            factors.append("Primary match (+50)")
        if expert.get('secondary_skills_match'):
            factors.append("Secondary skills (+20)")
        if expert.get('availability_bonus'):
            factors.append("Available (+30)")
        if expert.get('workload_bonus'):
            factors.append("Low workload (+20)")
        if expert.get('experience_bonus'):
            factors.append(f"{expert['experience_level']} experience")
        
        print(f"     Factors: {', '.join(factors)}")
    
    return result

def test_validate_assignment_rules():
    """
    Test 4: Validate business rules for assignment.
    
    What this tests:
    - GET /api/tickets/{id} endpoint
    - GET /api/experts/{id} endpoint
    - 5 business rule validations
    - experience_satisfies_complexity() helper
    """
    print("\n" + "="*60)
    print("TEST 4: Validate Assignment Rules")
    print("="*60)
    
    # Get a ticket and suggested experts
    tickets_result = list_open_tickets_impl(base_url="http://localhost:8000/api")
    if not tickets_result['data']:
        print("⚠️  No open tickets found")
        return None
    
    ticket_id = tickets_result['data'][0]['incident_id']
    
    match_result = match_ticket_to_expert_impl(
        ticket_id=ticket_id,
        base_url="http://localhost:8000/api"
    )
    
    if not match_result['data']['suggested_experts']:
        print("⚠️  No expert suggestions found")
        return None
    
    expert_id = match_result['data']['suggested_experts'][0]['expert_id']
    
    print(f"Validating ticket {ticket_id} with expert {expert_id}")
    
    # Validate assignment
    result = validate_assignment_rules_impl(
        ticket_id=ticket_id,
        expert_id=expert_id,
        base_url="http://localhost:8000/api"
    )
    
    assert result["success"] is True
    assert "data" in result
    
    validation = result['data']
    
    print(f"\n{'✅ VALID' if validation['valid'] else '❌ INVALID'} Assignment")
    print("\nValidation Results:")
    for reason in validation['reasons']:
        print(f"  {reason}")
    
    print("\nTicket Summary:")
    ticket = validation['ticket_summary']
    print(f"  {ticket['id']}: {ticket['title']}")
    print(f"  Status: {ticket['status']}, Priority: {ticket['priority']}")
    print(f"  Complexity: {ticket['complexity']}, Module: {ticket['module']}")
    
    print("\nExpert Summary:")
    expert = validation['expert_summary']
    print(f"  {expert['name']} (ID: {expert['id']})")
    print(f"  Availability: {expert['availability']}")
    print(f"  Workload: {expert['workload']}")
    print(f"  Experience: {expert['experience']}")
    print(f"  Primary Expertise: {expert['primary_expertise']}")
    
    return result

def test_auto_dispatch():
    """
    Test 5: Auto-dispatch open tickets.
    
    What this tests:
    - Full dispatch workflow
    - GET /api/tickets (filtered by Open)
    - GET /api/tickets/{id}/suggest-experts (for each ticket)
    - validate_assignment_rules_impl (for each suggestion)
    - create_assignment_impl (when valid match found)
    - parse_reason_flags() helper
    """
    print("\n" + "="*60)
    print("TEST 5: Auto-Dispatch Open Tickets")
    print("="*60)
    
    result = auto_dispatch_open_tickets_impl(
        max_assignments=5,  # Process up to 5 tickets
        base_url="http://localhost:8000/api"
    )
    
    assert result["success"] is True
    assert "data" in result
    
    data = result['data']
    summary = data['summary']
    
    print(f"\n✅ Auto-Dispatch Completed")
    print(f"\nSummary:")
    print(f"  Total Processed: {summary['total_tickets_processed']}")
    print(f"  Successful: {summary['successful_assignments']}")
    print(f"  Failed: {summary['failed_assignments']}")
    print(f"  Success Rate: {summary['success_rate']}")
    
    if data['assignments']:
        print(f"\nSuccessful Assignments:")
        for assignment in data['assignments']:
            print(f"\n  Ticket: {assignment['ticket_id']} - {assignment['ticket_title']}")
            print(f"  Expert: {assignment['expert_name']} (ID: {assignment['expert_id']})")
            print(f"  Score: {assignment['score']}")
            print(f"  Reason: {assignment['reason']}")
    
    if data['failed_assignments']:
        print(f"\nFailed Assignments:")
        for failure in data['failed_assignments']:
            print(f"  Ticket {failure['ticket_id']}: {failure['reason']}")
    
    return result

def main():
    """
    Run all tests in sequence.
    
    Test Flow:
    1. List open tickets
    2. List available experts
    3. Match a ticket to experts
    4. Validate assignment rules
    5. Auto-dispatch multiple tickets
    """
    print("\n" + "="*70)
    print("  MCP TOOLS FUNCTION TEST SUITE")
    print("="*70)
    print("\nTesting MCP implementation functions directly")
    print("API Base URL: http://localhost:8000/api")
    print("\nNOTE: FastAPI server must be running on port 8000")
    print("="*70)
    
    try:
        # Run tests
        test_list_open_tickets()
        test_list_available_experts()
        test_match_ticket_to_expert()
        test_validate_assignment_rules()
        test_auto_dispatch()
        
        print("\n" + "="*70)
        print("✅ ALL TESTS PASSED")
        print("="*70)
        
    except Exception as e:
        print("\n" + "="*70)
        print(f"❌ TEST FAILED: {str(e)}")
        print("="*70)
        raise

if __name__ == "__main__":
    main()
```

**What Each Test Validates**:

| Test | Function Tested | API Calls | Validates |
|------|----------------|-----------|-----------|
| 1 | list_open_tickets_impl | GET /tickets | Filtering, envelope structure |
| 2 | list_available_experts_impl | GET /experts | Availability filter, workload |
| 3 | match_ticket_to_expert_impl | GET /tickets/{id}, GET /tickets/{id}/suggest-experts | Scoring algorithm, ranking |
| 4 | validate_assignment_rules_impl | GET /tickets/{id}, GET /experts/{id} | 5 business rules |
| 5 | auto_dispatch_open_tickets_impl | Multiple endpoints | Full dispatch workflow |

**Running the Test**:
```bash
# Start API server first
python main.py

# In another terminal
python scripts/test_mcp_tools.py
```

---

### 4.3 Test Approach 2: REST API Tests

**File**: `scripts/test_rest_api.py`

**Purpose**: Test full system via HTTP calls to REST API endpoints.

```python
#!/usr/bin/env python3
"""
Test Ticket Dispatcher REST API using httpx.

This approach tests the full stack: HTTP → Router → Service → Database
"""

import httpx
from typing import Optional, Dict, Any

class DispatcherAPIClient:
    """
    HTTP client for Ticket Dispatcher API.
    
    Wraps httpx to provide high-level methods for each endpoint.
    """
    
    def __init__(self, base_url: str = "http://localhost:8000/api"):
        """
        Initialize API client.
        
        Args:
            base_url: Base URL for API (default: http://localhost:8000/api)
        """
        self.base_url = base_url
        self.client = httpx.Client(timeout=30.0)
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - close HTTP client."""
        self.client.close()
    
    # Dashboard Endpoints
    
    def get_dashboard_stats(self) -> Dict[str, Any]:
        """GET /dashboard/stats - Get system statistics."""
        response = self.client.get(f"{self.base_url}/dashboard/stats")
        response.raise_for_status()
        return response.json()
    
    # Ticket Endpoints
    
    def get_tickets(
        self,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        module: Optional[str] = None,
        limit: int = 50
    ) -> Dict[str, Any]:
        """GET /tickets - List tickets with filters."""
        params = {"limit": limit}
        if status:
            params["status"] = status
        if priority:
            params["priority"] = priority
        if module:
            params["module"] = module
        
        response = self.client.get(f"{self.base_url}/tickets", params=params)
        response.raise_for_status()
        return response.json()
    
    def get_ticket(self, ticket_id: str) -> Dict[str, Any]:
        """GET /tickets/{id} - Get specific ticket."""
        response = self.client.get(f"{self.base_url}/tickets/{ticket_id}")
        response.raise_for_status()
        return response.json()
    
    def suggest_experts_for_ticket(self, ticket_id: str) -> Dict[str, Any]:
        """GET /tickets/{id}/suggest-experts - Get expert suggestions."""
        response = self.client.get(
            f"{self.base_url}/tickets/{ticket_id}/suggest-experts"
        )
        response.raise_for_status()
        return response.json()
    
    # Expert Endpoints
    
    def get_experts(
        self,
        availability: Optional[str] = None,
        expertise: Optional[str] = None,
        limit: int = 50
    ) -> Dict[str, Any]:
        """GET /experts - List experts with filters."""
        params = {"limit": limit}
        if availability:
            params["availability"] = availability
        if expertise:
            params["expertise"] = expertise
        
        response = self.client.get(f"{self.base_url}/experts", params=params)
        response.raise_for_status()
        return response.json()
    
    def get_expert(self, expert_id: int) -> Dict[str, Any]:
        """GET /experts/{id} - Get specific expert."""
        response = self.client.get(f"{self.base_url}/experts/{expert_id}")
        response.raise_for_status()
        return response.json()
    
    def get_expert_workload(self, expert_id: int) -> Dict[str, Any]:
        """GET /experts/{id}/workload - Get expert workload stats."""
        response = self.client.get(
            f"{self.base_url}/experts/{expert_id}/workload"
        )
        response.raise_for_status()
        return response.json()
    
    # Assignment Endpoints
    
    def create_assignment(
        self,
        ticket_id: str,
        expert_id: int,
        assignment_reason: str
    ) -> Dict[str, Any]:
        """POST /assignments - Create new assignment."""
        payload = {
            "ticket_id": ticket_id,
            "expert_id": expert_id,
            "assignment_reason": assignment_reason
        }
        response = self.client.post(f"{self.base_url}/assignments", json=payload)
        response.raise_for_status()
        return response.json()
    
    def get_assignments(
        self,
        status: Optional[str] = None,
        expert_id: Optional[int] = None,
        limit: int = 50
    ) -> Dict[str, Any]:
        """GET /assignments - List assignments with filters."""
        params = {"limit": limit}
        if status:
            params["status"] = status
        if expert_id:
            params["expert_id"] = expert_id
        
        response = self.client.get(f"{self.base_url}/assignments", params=params)
        response.raise_for_status()
        return response.json()

def test_workflow():
    """
    Test comprehensive dispatcher workflow.
    
    Workflow Steps:
    1. Get dashboard stats (initial state)
    2. List open tickets
    3. Get details of first ticket
    4. List available experts
    5. Get details of first expert
    6. Get expert suggestions for ticket
    7. Create assignment
    8. Verify assignment was created
    9. Get dashboard stats (final state)
    """
    print("\n" + "="*70)
    print("  REST API WORKFLOW TEST")
    print("="*70)
    print("\nTesting full stack via HTTP calls")
    print("API Base URL: http://localhost:8000/api")
    print("="*70)
    
    with DispatcherAPIClient() as client:
        
        # Step 1: Get initial stats
        print("\n" + "="*60)
        print("STEP 1: Get Dashboard Stats (Initial)")
        print("="*60)
        
        initial_stats = client.get_dashboard_stats()
        print(f"✅ Total Tickets: {initial_stats['total_tickets']}")
        print(f"   Open: {initial_stats['open_tickets']}")
        print(f"   Critical: {initial_stats['critical_tickets']}")
        print(f"✅ Total Experts: {initial_stats['total_experts']}")
        print(f"   Available: {initial_stats['available_experts']}")
        print(f"✅ Active Assignments: {initial_stats['active_assignments']}")
        
        # Step 2: List open tickets
        print("\n" + "="*60)
        print("STEP 2: List Open Tickets")
        print("="*60)
        
        tickets_response = client.get_tickets(status="Open", limit=5)
        assert tickets_response["success"] is True
        tickets = tickets_response["data"]
        print(f"✅ Found {len(tickets)} open tickets")
        
        if not tickets:
            print("⚠️  No open tickets found - ending test")
            return
        
        # Step 3: Get ticket details
        print("\n" + "="*60)
        print("STEP 3: Get Ticket Details")
        print("="*60)
        
        ticket_id = tickets[0]["incident_id"]
        ticket_response = client.get_ticket(ticket_id)
        ticket = ticket_response["data"]
        
        print(f"✅ Ticket: {ticket['incident_id']}")
        print(f"   Title: {ticket['title']}")
        print(f"   Priority: {ticket['priority']}")
        print(f"   Module: {ticket['module']}")
        print(f"   Complexity: {ticket['complexity']}")
        
        # Step 4: List available experts
        print("\n" + "="*60)
        print("STEP 4: List Available Experts")
        print("="*60)
        
        experts_response = client.get_experts(availability="Available", limit=5)
        assert experts_response["success"] is True
        experts = experts_response["data"]
        print(f"✅ Found {len(experts)} available experts")
        
        if not experts:
            print("⚠️  No available experts - ending test")
            return
        
        # Step 5: Get expert details
        print("\n" + "="*60)
        print("STEP 5: Get Expert Details")
        print("="*60)
        
        expert_id = experts[0]["expert_id"]
        expert_response = client.get_expert(expert_id)
        expert = expert_response["data"]
        
        print(f"✅ Expert: {expert['name']} (ID: {expert['expert_id']})")
        print(f"   Primary: {expert['primary_expertise']}")
        print(f"   Experience: {expert['experience_level']}")
        print(f"   Workload: {expert['current_tickets']}/{expert['max_concurrent_tickets']}")
        
        # Step 6: Get expert suggestions
        print("\n" + "="*60)
        print("STEP 6: Get Expert Suggestions for Ticket")
        print("="*60)
        
        suggestions_response = client.suggest_experts_for_ticket(ticket_id)
        assert suggestions_response["success"] is True
        suggestions = suggestions_response["data"]
        
        print(f"✅ Found {len(suggestions)} expert suggestions")
        print("\nTop 3 matches:")
        for i, expert in enumerate(suggestions[:3], 1):
            print(f"  {i}. {expert['name']} - Score: {expert['score']}")
        
        # Step 7: Create assignment
        print("\n" + "="*60)
        print("STEP 7: Create Assignment")
        print("="*60)
        
        best_expert = suggestions[0]
        assignment_response = client.create_assignment(
            ticket_id=ticket_id,
            expert_id=best_expert["expert_id"],
            assignment_reason=f"Best match (Score: {best_expert['score']})"
        )
        
        assert assignment_response["success"] is True
        assignment = assignment_response["data"]
        
        print(f"✅ Assignment Created")
        print(f"   Assignment ID: {assignment['assignment_id']}")
        print(f"   Ticket: {assignment['ticket_id']}")
        print(f"   Expert: {assignment['expert_name']}")
        print(f"   Reason: {assignment['assignment_reason']}")
        
        # Step 8: Verify assignment
        print("\n" + "="*60)
        print("STEP 8: Verify Assignment")
        print("="*60)
        
        assignments_response = client.get_assignments(status="active", limit=1)
        assert assignments_response["success"] is True
        active_assignments = assignments_response["data"]
        
        print(f"✅ Found {len(active_assignments)} active assignments")
        if active_assignments:
            latest = active_assignments[0]
            print(f"   Latest: Ticket {latest['ticket_id']} → Expert {latest['expert_name']}")
        
        # Step 9: Get final stats
        print("\n" + "="*60)
        print("STEP 9: Get Dashboard Stats (Final)")
        print("="*60)
        
        final_stats = client.get_dashboard_stats()
        print(f"✅ Active Assignments: {final_stats['active_assignments']}")
        print(f"   Change: +{final_stats['active_assignments'] - initial_stats['active_assignments']}")
        
        print("\n" + "="*70)
        print("✅ WORKFLOW TEST COMPLETED SUCCESSFULLY")
        print("="*70)

def main():
    """Run REST API tests."""
    try:
        test_workflow()
    except httpx.HTTPError as e:
        print(f"\n❌ HTTP Error: {e}")
        print("\nMake sure FastAPI server is running:")
        print("  python main.py")
        raise
    except Exception as e:
        print(f"\n❌ Test Failed: {e}")
        raise

if __name__ == "__main__":
    main()
```

**What This Tests**:
1. **HTTP Layer**: Validates request/response handling
2. **Router Layer**: Tests all endpoint paths
3. **Service Layer**: Validates business logic execution
4. **Database Layer**: Confirms data persistence
5. **Full Workflow**: Tests real-world usage scenario

**Running the Test**:
```bash
# Start API server first
python main.py

# In another terminal
python scripts/test_rest_api.py
```

---

## 5. Code-to-Test Mapping

### 5.1 MCP Tools → API Endpoints → Services

| MCP Tool | API Endpoint(s) Called | Service(s) Used | What's Tested |
|----------|----------------------|----------------|---------------|
| list_open_tickets_impl | GET /api/tickets | TicketService.get_all_tickets() | Ticket filtering, pagination |
| list_available_experts_impl | GET /api/experts | ExpertService.get_all_experts() | Expert filtering, workload calculation |
| match_ticket_to_expert_impl | GET /api/tickets/{id}<br>GET /api/tickets/{id}/suggest-experts | TicketService.get_ticket_by_id()<br>MatchingService.suggest_experts() | Ticket retrieval, expert scoring algorithm |
| validate_assignment_rules_impl | GET /api/tickets/{id}<br>GET /api/experts/{id} | TicketService.get_ticket_by_id()<br>ExpertService.get_expert_by_id() | Business rule validation, experience-complexity matching |
| create_assignment_impl | POST /api/assignments | AssignmentService.create_assignment() | Assignment creation, capacity validation, availability updates |
| auto_dispatch_open_tickets_impl | GET /api/tickets<br>GET /api/tickets/{id}/suggest-experts<br>POST /api/assignments | TicketService.get_all_tickets()<br>MatchingService.suggest_experts()<br>AssignmentService.create_assignment() | Full dispatch workflow, multi-ticket processing |

### 5.2 REST API Tests → Endpoints

| Test Step | HTTP Method | Endpoint | Service | Database Operation |
|-----------|------------|----------|---------|-------------------|
| 1. Get dashboard stats | GET | /api/dashboard/stats | Direct DB queries | SELECT (aggregations) |
| 2. List open tickets | GET | /api/tickets?status=Open | TicketService | SELECT (filtered) |
| 3. Get ticket details | GET | /api/tickets/{id} | TicketService | SELECT (with JOIN) |
| 4. List available experts | GET | /api/experts?availability=Available | ExpertService | SELECT (filtered with workload) |
| 5. Get expert details | GET | /api/experts/{id} | ExpertService | SELECT (single expert) |
| 6. Get expert suggestions | GET | /api/tickets/{id}/suggest-experts | MatchingService | SELECT (all experts with scoring) |
| 7. Create assignment | POST | /api/assignments | AssignmentService | INSERT + UPDATE (assignment + availability) |
| 8. Verify assignment | GET | /api/assignments?status=active | AssignmentService | SELECT (with JOIN) |
| 9. Get final stats | GET | /api/dashboard/stats | Direct DB queries | SELECT (aggregations) |

### 5.3 Service Methods → Database Queries

| Service Method | SQL Operation | Tables Involved |
|----------------|--------------|-----------------|
| TicketService.get_all_tickets() | SELECT with WHERE | tickets |
| TicketService.get_ticket_by_id() | SELECT with LEFT JOIN | tickets, ticket_assignments, experts |
| ExpertService.get_all_experts() | SELECT with LEFT JOIN, GROUP BY | experts, ticket_assignments |
| ExpertService.get_expert_workload() | SELECT with COUNT, JOIN | experts, ticket_assignments |
| MatchingService.suggest_experts() | SELECT with LEFT JOIN, GROUP BY, scoring logic | experts, ticket_assignments |
| AssignmentService.create_assignment() | INSERT, UPDATE | ticket_assignments, experts |
| AssignmentService.unassign_ticket() | UPDATE (two tables) | ticket_assignments, experts |

---

## 6. Architecture Patterns

### 6.1 The `*_impl` Pattern

**Problem**: MCP decorators wrap functions, making them hard to test.

**Solution**: Separate core logic into `*_impl` functions.

```python
# Pattern Structure:
def function_name_impl(..., base_url: str = API_BASE_URL) -> dict:
    """Core implementation - directly testable."""
    # Business logic here
    return result

@mcp.tool()
def function_name(...) -> dict:
    """MCP interface - delegates to _impl."""
    return function_name_impl(...)
```

**Benefits**:
- ✅ Tests don't need MCP runtime
- ✅ Easy to mock HTTP calls with `base_url` parameter
- ✅ Clear separation of concerns
- ✅ Reusable logic

### 6.2 Service Layer Pattern

**Structure**:
```
Router (HTTP) → Service (Business Logic) → Database (SQL)
```

**Benefits**:
- ✅ Business logic independent of HTTP framework
- ✅ Easy to test services without HTTP
- ✅ Can reuse services in different contexts (API, CLI, MCP)
- ✅ Single source of truth for business rules

### 6.3 Repository Pattern (Database Class)

**Structure**:
```python
class Database:
    def execute_query(self, sql, params) -> list
    def execute_one(self, sql, params) -> row
    def execute_update(self, sql, params) -> int
    def execute_insert(self, sql, params) -> int
```

**Benefits**:
- ✅ Abstracts SQL execution
- ✅ Automatic connection management (context manager)
- ✅ Parameterized queries prevent SQL injection
- ✅ Easy to swap database implementations

### 6.4 Response Envelope Pattern

**Structure**:
```python
# Success
{
    "success": True,
    "data": {...},
    "message": "Operation successful",
    "total_count": 42  # Optional
}

# Error
{
    "success": False,
    "message": "Error description"
}
```

**Benefits**:
- ✅ Consistent response format
- ✅ Easy to check for success/failure
- ✅ Predictable structure for clients

### 6.5 Router Pattern (FastAPI)

**Structure**:
```python
# Organize endpoints by domain
routers/
    tickets.py      # /api/tickets/*
    experts.py      # /api/experts/*
    assignments.py  # /api/assignments/*
    dashboard.py    # /api/dashboard/*
```

**Benefits**:
- ✅ Clear code organization
- ✅ Easy to find related endpoints
- ✅ Can test routers independently
- ✅ Modular API structure

---

## 7. Quick Reference

### 7.1 Starting the System

```bash
# 1. Start REST API Server
python main.py
# API will run on http://localhost:8000
# Swagger UI: http://localhost:8000/docs

# 2. Run MCP Function Tests
python scripts/test_mcp_tools.py

# 3. Run REST API Tests
python scripts/test_rest_api.py
```

### 7.2 Key Files Quick Reference

| File | Purpose | Key Contents |
|------|---------|-------------|
| mcp_server/server.py | MCP tools | 6 tools + helpers |
| mcp_server/utils/http.py | HTTP utilities | api_get(), api_post(), envelopes |
| services/assignment_service.py | Assignment logic | create_assignment(), validation |
| services/expert_service.py | Expert management | get_experts(), workload tracking |
| services/ticket_service.py | Ticket operations | get_tickets(), CRUD |
| services/matching_service.py | Smart matching | suggest_experts(), scoring |
| routers/tickets.py | Ticket API | 10 ticket endpoints |
| routers/experts.py | Expert API | 7 expert endpoints |
| routers/assignments.py | Assignment API | 6 assignment endpoints |
| routers/dashboard.py | Stats API | Dashboard aggregations |
| main.py | Application entry | FastAPI app, CORS, routers |
| database.py | Database layer | Connection, query execution |
| scripts/test_mcp_tools.py | Function tests | Tests *_impl functions |
| scripts/test_rest_api.py | API tests | Tests via HTTP |

### 7.3 Important Concepts

**MCP Server**:
- Exposes dispatcher logic as callable tools
- Uses stdio protocol
- Makes HTTP calls to REST API
- 6 tools: list, match, validate, assign, auto-dispatch

**Smart Matching Algorithm**:
- Primary expertise: +50
- Secondary skills: +20/skill
- Availability: +30 (Available) / +10 (Busy)
- Workload: +20 (<50%) / +10 (50-80%)
- Experience: +15 (Senior) / +10 (Mid) / +5 (Junior)

**Business Rules**:
1. Ticket must be "Open"
2. Expert must be "Available"
3. Expert must have capacity
4. Experience must match complexity
5. Expert must have relevant skills

**Testing**:
- **Approach 1**: Direct function calls (fast, unit-level)
- **Approach 2**: HTTP calls (comprehensive, integration-level)

---

## 🎓 Learning Path Recommendation

1. **Start here**: Read Section 1 (Introduction) to understand the system
2. **MCP Server**: Read Section 2 to understand MCP tools and the *_impl pattern
3. **Backend**: Read Section 3 to understand services, routers, database
4. **Testing**: Read Section 4 to see how tests validate the system
5. **Mapping**: Use Section 5 to trace from MCP tools → API → Services → Database
6. **Patterns**: Read Section 6 to understand architecture decisions
7. **Reference**: Keep Section 7 handy for quick lookups

---

## 📝 Notes

- All code examples include inline comments explaining each step
- Cross-references link related concepts together
- Each section builds on previous sections
- Use VS Code's outline view to navigate sections easily

**Questions to Consider While Learning**:
- Why is the *_impl pattern important for testing?
- How does the scoring algorithm prioritize experts?
- What happens when an expert reaches max capacity?
- Why use separate Service and Router layers?
- How do the two test approaches complement each other?

---

**Last Updated**: January 2026
**Version**: 1.0.0
**Author**: Ticket Dispatcher Development Team
