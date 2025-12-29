"""
Assignment management API endpoints.
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from models.schemas import AssignmentCreate, AssignmentUpdate, AssignmentResponse, PaginatedResponse
from services.assignment_service import AssignmentService

router = APIRouter(prefix="/api/assignments", tags=["Assignments"])


class ReassignRequest(BaseModel):
    """Request model for reassigning a ticket."""
    new_expert_id: str


@router.get("", response_model=PaginatedResponse)
def list_assignments(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    expert_id: Optional[str] = Query(None, description="Filter by expert id"),
    active: Optional[bool] = Query(None, description="Filter by active assignments"),
    ticket_id: Optional[str] = Query(None, description="Filter by ticket id")
):
    """
    Get paginated list of assignments with optional filters.
    """
    result = AssignmentService.get_all_assignments(
        page=page,
        page_size=page_size,
        expert_id=expert_id,
        active=active,
        ticket_id=ticket_id
    )
    return result


@router.post("", response_model=AssignmentResponse, status_code=201)
def create_assignment(assignment: AssignmentCreate):
    """
    Create a new assignment (assign ticket to expert).
    """
    try:
        new_assignment = AssignmentService.create_assignment(assignment)
        return new_assignment
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating assignment: {str(e)}")


@router.get("/{assignment_id}", response_model=AssignmentResponse)
def get_assignment(assignment_id: int):
    """
    Get a specific assignment by ID.
    """
    assignment = AssignmentService.get_assignment_by_id(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail=f"Assignment {assignment_id} not found")
    return assignment


@router.put("/{assignment_id}", response_model=AssignmentResponse)
def update_assignment(assignment_id: int, assignment: AssignmentUpdate):
    """
    Update an existing assignment.
    """
    try:
        updated_assignment = AssignmentService.update_assignment(assignment_id, assignment)
        if not updated_assignment:
            raise HTTPException(status_code=404, detail=f"Assignment {assignment_id} not found")
        return updated_assignment
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating assignment: {str(e)}")


@router.post("/{assignment_id}/unassign", status_code=204)
def unassign(assignment_id: int):
    """
    Mark an assignment as unassigned.
    """
    try:
        success = AssignmentService.unassign_ticket(assignment_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Assignment {assignment_id} not found")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error unassigning: {str(e)}")


@router.post("/{assignment_id}/reassign", response_model=AssignmentResponse)
def reassign(assignment_id: int, request: ReassignRequest):
    """
    Reassign a ticket from current expert to a new expert.
    """
    try:
        new_assignment = AssignmentService.reassign_ticket(assignment_id, request.new_expert_id)
        return new_assignment
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reassigning ticket: {str(e)}")
