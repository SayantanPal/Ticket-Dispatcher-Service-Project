"""
Expert management API endpoints.
"""
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query
from models.schemas import (
    ExpertCreate, ExpertUpdate, ExpertResponse, ExpertWorkload,
    TicketResponse, PaginatedResponse, AvailabilityStatus
)
from services.expert_service import ExpertService

router = APIRouter(prefix="/api/experts", tags=["Experts"])


@router.get("", response_model=PaginatedResponse)
def get_experts(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    availability_status: Optional[AvailabilityStatus] = Query(None, description="Filter by availability status"),
    primary_expertise: Optional[str] = Query(None, description="Filter by primary expertise")
):
    """
    Get paginated list of experts with optional filters.
    """
    result = ExpertService.get_all_experts(
        page=page,
        page_size=page_size,
        availability_status=availability_status.value if availability_status else None,
        primary_expertise=primary_expertise
    )
    return result


@router.get("/{expert_id}", response_model=ExpertResponse)
def get_expert(expert_id: str):
    """
    Get a specific expert by ID.
    """
    expert = ExpertService.get_expert_by_id(expert_id)
    if not expert:
        raise HTTPException(status_code=404, detail=f"Expert {expert_id} not found")
    return expert


@router.post("", response_model=ExpertResponse, status_code=201)
def create_expert(expert: ExpertCreate):
    """
    Create a new expert.
    """
    try:
        new_expert = ExpertService.create_expert(expert)
        return new_expert
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating expert: {str(e)}")


@router.put("/{expert_id}", response_model=ExpertResponse)
def update_expert(expert_id: str, expert: ExpertUpdate):
    """
    Update an existing expert.
    """
    try:
        updated_expert = ExpertService.update_expert(expert_id, expert)
        if not updated_expert:
            raise HTTPException(status_code=404, detail=f"Expert {expert_id} not found")
        return updated_expert
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating expert: {str(e)}")


@router.delete("/{expert_id}", status_code=204)
def delete_expert(expert_id: str):
    """
    Delete an expert. Cannot delete if expert has active ticket assignments.
    """
    try:
        success = ExpertService.delete_expert(expert_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Expert {expert_id} not found")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting expert: {str(e)}")


@router.get("/{expert_id}/workload", response_model=ExpertWorkload)
def get_expert_workload(expert_id: str):
    """
    Get workload statistics for an expert.
    """
    expert = ExpertService.get_expert_by_id(expert_id)
    if not expert:
        raise HTTPException(status_code=404, detail=f"Expert {expert_id} not found")
    
    workload = ExpertService.get_expert_workload(expert_id)
    return workload


@router.get("/{expert_id}/tickets", response_model=List[TicketResponse])
def get_expert_tickets(expert_id: str):
    """
    Get all tickets currently assigned to an expert.
    """
    expert = ExpertService.get_expert_by_id(expert_id)
    if not expert:
        raise HTTPException(status_code=404, detail=f"Expert {expert_id} not found")
    
    tickets = ExpertService.get_expert_assigned_tickets(expert_id)
    return tickets
