"""
Expert service - Business logic for expert operations
"""
from typing import List, Optional, Dict, Any
from database import db
from models.schemas import ExpertCreate, ExpertUpdate


class ExpertService:
    """Service class for expert operations"""
    
    @staticmethod
    def get_all_experts(
        availability_status: Optional[str] = None,
        primary_expertise: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        """Get all experts with optional filtering and pagination"""
        # Build query with filters
        query = "SELECT * FROM experts WHERE 1=1"
        params = []
        
        if availability_status:
            query += " AND availability_status = ?"
            params.append(availability_status)
        
        if primary_expertise:
            query += " AND primary_expertise = ?"
            params.append(primary_expertise)
        
        # Get total count
        count_query = query.replace("SELECT *", "SELECT COUNT(*)")
        total = db.execute_one(count_query, tuple(params))['COUNT(*)']
        
        # Add pagination
        offset = (page - 1) * page_size
        query += " ORDER BY name LIMIT ? OFFSET ?"
        params.extend([page_size, offset])
        
        experts = db.execute_query(query, tuple(params))
        
        return {
            "items": experts,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }
    
    @staticmethod
    def get_expert_by_id(expert_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific expert by ID"""
        query = "SELECT * FROM experts WHERE expert_id = ?"
        return db.execute_one(query, (expert_id,))
    
    @staticmethod
    def create_expert(expert: ExpertCreate) -> Dict[str, Any]:
        """Create a new expert"""
        # Check if expert ID already exists
        existing = ExpertService.get_expert_by_id(expert.expert_id)
        if existing:
            raise ValueError(f"Expert with ID {expert.expert_id} already exists")
        
        # Check if email already exists
        email_check = db.execute_one("SELECT expert_id FROM experts WHERE email = ?", (expert.email,))
        if email_check:
            raise ValueError(f"Expert with email {expert.email} already exists")
        
        query = """
            INSERT INTO experts (
                expert_id, name, email, primary_expertise, secondary_skills,
                experience_level, availability_status, max_concurrent_tickets,
                specialization_notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        db.execute_insert(query, (
            expert.expert_id,
            expert.name,
            expert.email,
            expert.primary_expertise,
            expert.secondary_skills,
            expert.experience_level.value,
            expert.availability_status.value,
            expert.max_concurrent_tickets,
            expert.specialization_notes
        ))
        
        return ExpertService.get_expert_by_id(expert.expert_id)
    
    @staticmethod
    def update_expert(expert_id: str, expert_update: ExpertUpdate) -> Optional[Dict[str, Any]]:
        """Update an existing expert"""
        # Check if expert exists
        existing = ExpertService.get_expert_by_id(expert_id)
        if not existing:
            return None
        
        # If email is being updated, check it doesn't already exist for another expert
        if expert_update.email:
            email_check = db.execute_one(
                "SELECT expert_id FROM experts WHERE email = ? AND expert_id != ?",
                (expert_update.email, expert_id)
            )
            if email_check:
                raise ValueError(f"Expert with email {expert_update.email} already exists")
        
        # Build dynamic update query
        update_fields = []
        params = []
        
        if expert_update.name is not None:
            update_fields.append("name = ?")
            params.append(expert_update.name)
        
        if expert_update.email is not None:
            update_fields.append("email = ?")
            params.append(expert_update.email)
        
        if expert_update.primary_expertise is not None:
            update_fields.append("primary_expertise = ?")
            params.append(expert_update.primary_expertise)
        
        if expert_update.secondary_skills is not None:
            update_fields.append("secondary_skills = ?")
            params.append(expert_update.secondary_skills)
        
        if expert_update.experience_level is not None:
            update_fields.append("experience_level = ?")
            params.append(expert_update.experience_level.value)
        
        if expert_update.availability_status is not None:
            update_fields.append("availability_status = ?")
            params.append(expert_update.availability_status.value)
        
        if expert_update.max_concurrent_tickets is not None:
            update_fields.append("max_concurrent_tickets = ?")
            params.append(expert_update.max_concurrent_tickets)
        
        if expert_update.specialization_notes is not None:
            update_fields.append("specialization_notes = ?")
            params.append(expert_update.specialization_notes)
        
        if not update_fields:
            return existing
        
        params.append(expert_id)
        query = f"UPDATE experts SET {', '.join(update_fields)} WHERE expert_id = ?"
        
        db.execute_update(query, tuple(params))
        return ExpertService.get_expert_by_id(expert_id)
    
    @staticmethod
    def delete_expert(expert_id: str) -> bool:
        """Delete an expert"""
        # Check if expert exists
        existing = ExpertService.get_expert_by_id(expert_id)
        if not existing:
            return False
        
        # Check if expert has active assignments
        active_tickets = db.execute_query(
            "SELECT incident_id FROM tickets WHERE assigned_expert_id = ? AND status IN ('Open', 'In Progress')",
            (expert_id,)
        )
        if active_tickets:
            raise ValueError(
                f"Cannot delete expert {expert_id}: has {len(active_tickets)} active ticket(s). "
                "Please reassign or resolve these tickets first."
            )
        
        # Unassign any resolved/closed tickets
        db.execute_update(
            "UPDATE tickets SET assigned_expert_id = NULL, assigned_date = NULL WHERE assigned_expert_id = ?",
            (expert_id,)
        )
        
        # Update assignment history to mark them as unassigned
        db.execute_update(
            "UPDATE ticket_assignments SET unassigned_date = datetime('now') WHERE expert_id = ? AND unassigned_date IS NULL",
            (expert_id,)
        )
        
        # Delete expert
        rows_affected = db.execute_update("DELETE FROM experts WHERE expert_id = ?", (expert_id,))
        return rows_affected > 0
    
    @staticmethod
    def get_expert_workload(expert_id: str) -> Optional[Dict[str, Any]]:
        """Get workload statistics for an expert"""
        expert = ExpertService.get_expert_by_id(expert_id)
        if not expert:
            return None
        
        # Get current assigned tickets
        assigned_tickets = db.execute_query(
            """
            SELECT incident_id, title, priority, status
            FROM tickets
            WHERE assigned_expert_id = ? AND status IN ('Open', 'In Progress')
            ORDER BY priority DESC, created_date ASC
            """,
            (expert_id,)
        )
        
        current_tickets = len(assigned_tickets)
        max_tickets = expert['max_concurrent_tickets']
        utilization = (current_tickets / max_tickets * 100) if max_tickets > 0 else 0
        
        return {
            "expert_id": expert_id,
            "name": expert['name'],
            "current_tickets": current_tickets,
            "max_concurrent_tickets": max_tickets,
            "utilization_percentage": round(utilization, 2),
            "availability_status": expert['availability_status'],
            "assigned_tickets": [ticket['incident_id'] for ticket in assigned_tickets]
        }
    
    @staticmethod
    def get_expert_assigned_tickets(expert_id: str) -> List[Dict[str, Any]]:
        """Get all tickets currently assigned to an expert"""
        expert = ExpertService.get_expert_by_id(expert_id)
        if not expert:
            return []
        
        query = """
            SELECT 
                t.*,
                ta.assigned_date as assignment_date,
                ta.assignment_notes
            FROM tickets t
            LEFT JOIN ticket_assignments ta ON t.incident_id = ta.ticket_id 
                AND ta.expert_id = ? 
                AND ta.unassigned_date IS NULL
            WHERE t.assigned_expert_id = ?
            ORDER BY 
                CASE t.priority
                    WHEN 'Critical' THEN 1
                    WHEN 'High' THEN 2
                    WHEN 'Medium' THEN 3
                    WHEN 'Low' THEN 4
                END,
                t.created_date ASC
        """
        return db.execute_query(query, (expert_id, expert_id))
