"""
Pydantic schemas for request/response validation
"""
from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field, EmailStr, field_validator
from enum import Enum


# Enums for validation
class ExperienceLevel(str, Enum):
    SENIOR = "Senior"
    MID_LEVEL = "Mid-Level"
    JUNIOR = "Junior"


class AvailabilityStatus(str, Enum):
    AVAILABLE = "Available"
    BUSY = "Busy"
    UNAVAILABLE = "Unavailable"


class Priority(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class TicketStatus(str, Enum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    CLOSED = "Closed"


class Complexity(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


# Expert Schemas
class ExpertBase(BaseModel):
    """Base schema for expert data"""
    name: str = Field(..., min_length=1, max_length=200)
    email: EmailStr
    primary_expertise: str = Field(..., min_length=1, max_length=200)
    secondary_skills: Optional[str] = None
    experience_level: ExperienceLevel
    availability_status: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    max_concurrent_tickets: int = Field(default=3, ge=1, le=20)
    specialization_notes: Optional[str] = None


class ExpertCreate(ExpertBase):
    """Schema for creating a new expert"""
    expert_id: str = Field(..., min_length=1, max_length=50)


class ExpertUpdate(BaseModel):
    """Schema for updating an expert (all fields optional)"""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    email: Optional[EmailStr] = None
    primary_expertise: Optional[str] = Field(None, min_length=1, max_length=200)
    secondary_skills: Optional[str] = None
    experience_level: Optional[ExperienceLevel] = None
    availability_status: Optional[AvailabilityStatus] = None
    max_concurrent_tickets: Optional[int] = Field(None, ge=1, le=20)
    specialization_notes: Optional[str] = None


class ExpertResponse(ExpertBase):
    """Schema for expert response"""
    expert_id: str
    created_at: str
    
    class Config:
        from_attributes = True


class ExpertWorkload(BaseModel):
    """Schema for expert workload statistics"""
    expert_id: str
    name: str
    current_tickets: int
    max_concurrent_tickets: int
    utilization_percentage: float
    availability_status: str
    assigned_tickets: List[str] = []


# Ticket Schemas
class TicketBase(BaseModel):
    """Base schema for ticket data"""
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    priority: Priority
    category: Optional[str] = Field(None, max_length=100)
    module: str = Field(..., min_length=1, max_length=100)
    complexity: Optional[Complexity] = None
    customer_id: Optional[str] = Field(None, max_length=50)


class TicketCreate(TicketBase):
    """Schema for creating a new ticket"""
    incident_id: str = Field(..., min_length=1, max_length=50)
    created_date: Optional[str] = None
    
    @field_validator('created_date')
    @classmethod
    def validate_created_date(cls, v):
        if v is None:
            return datetime.now().isoformat()
        return v


class TicketUpdate(BaseModel):
    """Schema for updating a ticket (all fields optional)"""
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    priority: Optional[Priority] = None
    category: Optional[str] = Field(None, max_length=100)
    module: Optional[str] = Field(None, min_length=1, max_length=100)
    status: Optional[TicketStatus] = None
    complexity: Optional[Complexity] = None
    customer_id: Optional[str] = Field(None, max_length=50)


class TicketResponse(TicketBase):
    """Schema for ticket response"""
    incident_id: str
    status: str
    created_date: str
    assigned_expert_id: Optional[str] = None
    assigned_date: Optional[str] = None
    
    class Config:
        from_attributes = True


# Assignment Schemas
class AssignmentCreate(BaseModel):
    """Schema for creating a new assignment"""
    ticket_id: str = Field(..., min_length=1, max_length=50)
    expert_id: str = Field(..., min_length=1, max_length=50)
    assignment_notes: Optional[str] = None


class AssignmentUpdate(BaseModel):
    """Schema for updating an assignment"""
    assignment_notes: Optional[str] = None
    unassigned_date: Optional[str] = None


class AssignmentResponse(BaseModel):
    """Schema for assignment response"""
    assignment_id: int
    ticket_id: str
    expert_id: str
    assigned_date: str
    unassigned_date: Optional[str] = None
    assignment_notes: Optional[str] = None
    
    class Config:
        from_attributes = True


# Expert Suggestion Schema
class ExpertSuggestion(BaseModel):
    """Schema for expert suggestions from matching algorithm"""
    expert_id: str
    name: str
    primary_expertise: str
    experience_level: str
    availability_status: str
    current_workload: int
    max_concurrent_tickets: int
    match_score: float
    match_reason: str


# Dashboard Schema
class ExpertUtilization(BaseModel):
    """Schema for expert utilization data"""
    name: str
    primary_expertise: str
    assigned_tickets: int
    max_concurrent_tickets: int
    utilization_percentage: float


class DashboardStats(BaseModel):
    """Schema for dashboard statistics"""
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int
    closed_tickets: int
    unassigned_tickets: int
    critical_tickets: int
    high_priority_tickets: int
    total_experts: int
    available_experts: int
    busy_experts: int
    on_leave_experts: int
    total_assignments: int
    active_assignments: int
    tickets_by_priority: dict
    tickets_by_status: dict
    tickets_by_module: dict
    expert_utilization: List[ExpertUtilization]


# Pagination Schema
class PaginatedResponse(BaseModel):
    """Generic schema for paginated responses"""
    items: List[Any]
    total: int
    page: int
    page_size: int
    total_pages: int
