"""
Ticket management API endpoints.
"""
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query
from models.schemas import (
    TicketCreate, TicketUpdate, TicketResponse, AssignmentResponse,
    PaginatedResponse, Priority, TicketStatus, ExpertSuggestion
)
from services.ticket_service import TicketService
from services.matching_service import MatchingService
from services.assignment_service import AssignmentService
from models.schemas import AssignmentCreate

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])


@router.get("", response_model=PaginatedResponse)
def get_tickets(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: Optional[TicketStatus] = Query(None, description="Filter by status"),
    priority: Optional[Priority] = Query(None, description="Filter by priority"),
    module: Optional[str] = Query(None, description="Filter by module"),
    assigned_only: Optional[bool] = Query(None, description="Show only assigned tickets")
):
    """
    Get paginated list of tickets with optional filters.
    """
    result = TicketService.get_all_tickets(
        page=page,
        page_size=page_size,
        status=status.value if status else None,
        priority=priority.value if priority else None,
        module=module,
        assigned_only=assigned_only
    )
    return result


@router.get("/{incident_id}", response_model=TicketResponse)
def get_ticket(incident_id: str):
    """
    Get a specific ticket by ID.
    """
    ticket = TicketService.get_ticket_by_id(incident_id)
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket {incident_id} not found")
    return ticket


@router.post("", response_model=TicketResponse, status_code=201)
def create_ticket(ticket: TicketCreate):
    """
    Create a new ticket.
    """
    try:
        new_ticket = TicketService.create_ticket(ticket)
        return new_ticket
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating ticket: {str(e)}")


@router.put("/{incident_id}", response_model=TicketResponse)
def update_ticket(incident_id: str, ticket: TicketUpdate):
    """
    Update an existing ticket.
    """
    try:
        updated_ticket = TicketService.update_ticket(incident_id, ticket)
        if not updated_ticket:
            raise HTTPException(status_code=404, detail=f"Ticket {incident_id} not found")
        return updated_ticket
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating ticket: {str(e)}")


@router.delete("/{incident_id}", status_code=204)
def delete_ticket(incident_id: str):
    """
    Delete a ticket.
    """
    try:
        success = TicketService.delete_ticket(incident_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Ticket {incident_id} not found")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting ticket: {str(e)}")


@router.get("/{incident_id}/assignments", response_model=List[AssignmentResponse])
def get_ticket_assignments(incident_id: str):
    """
    Get assignment history for a ticket.
    """
    ticket = TicketService.get_ticket_by_id(incident_id)
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket {incident_id} not found")
    
    assignments = TicketService.get_ticket_assignments(incident_id)
    return assignments


@router.post("/{incident_id}/assign", response_model=AssignmentResponse, status_code=201)
def assign_ticket(incident_id: str, expert_id: str):
    """
    Assign a ticket to an expert.
    """
    try:
        assignment = AssignmentService.create_assignment(AssignmentCreate(
            ticket_id=incident_id,
            expert_id=expert_id
        ))
        return assignment
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error assigning ticket: {str(e)}")


@router.post("/{incident_id}/unassign", status_code=204)
def unassign_ticket(incident_id: str):
    """
    Unassign a ticket from its current expert.
    """
    try:
        success = TicketService.unassign_ticket(incident_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Ticket {incident_id} not found or not assigned")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error unassigning ticket: {str(e)}")


@router.get("/{incident_id}/suggest-experts", response_model=List[ExpertSuggestion])
def suggest_experts_for_ticket(
    incident_id: str,
    limit: int = Query(5, ge=1, le=20, description="Maximum number of suggestions")
):
    """
    Get smart suggestions for experts who can handle this ticket.
    """
    ticket = TicketService.get_ticket_by_id(incident_id)
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket {incident_id} not found")
    
    suggestions = MatchingService.suggest_experts(incident_id, limit)
    return suggestions


@router.get("/{incident_id}/matching-stats")
def get_matching_statistics(incident_id: str):
    """
    Get statistics about potential expert matches for a ticket.
    """
    ticket = TicketService.get_ticket_by_id(incident_id)
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket {incident_id} not found")
    
    stats = MatchingService.get_matching_statistics(incident_id)
    return stats
