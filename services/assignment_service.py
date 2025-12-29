"""
Assignment service - Business logic for ticket assignment operations
"""
from typing import Optional, Dict, Any, List
from datetime import datetime
from database import db
from models.schemas import AssignmentCreate, AssignmentUpdate
from services.ticket_service import TicketService
from services.expert_service import ExpertService


class AssignmentService:
    """Service class for assignment operations"""
    
    @staticmethod
    def create_assignment(assignment: AssignmentCreate) -> Dict[str, Any]:
        """Create a new ticket assignment with validation"""
        # Validate ticket exists
        ticket = TicketService.get_ticket_by_id(assignment.ticket_id)
        if not ticket:
            raise ValueError(f"Ticket {assignment.ticket_id} not found")
        
        # Validate expert exists
        expert = ExpertService.get_expert_by_id(assignment.expert_id)
        if not expert:
            raise ValueError(f"Expert {assignment.expert_id} not found")
        
        # Check if ticket is already assigned to another expert
        if ticket['assigned_expert_id'] and ticket['assigned_expert_id'] != assignment.expert_id:
            raise ValueError(
                f"Ticket {assignment.ticket_id} is already assigned to expert {ticket['assigned_expert_id']}. "
                "Please unassign first or use the update endpoint."
            )
        
        # Check expert availability
        if expert['availability_status'] == 'Unavailable':
            raise ValueError(f"Expert {assignment.expert_id} is currently unavailable")
        
        # Check expert workload
        workload = ExpertService.get_expert_workload(assignment.expert_id)
        if workload['current_tickets'] >= workload['max_concurrent_tickets']:
            raise ValueError(
                f"Expert {assignment.expert_id} has reached maximum capacity "
                f"({workload['current_tickets']}/{workload['max_concurrent_tickets']} tickets)"
            )
        
        # Close any previous open assignments for this ticket
        db.execute_update(
            "UPDATE ticket_assignments SET unassigned_date = ? WHERE ticket_id = ? AND unassigned_date IS NULL",
            (datetime.now().isoformat(), assignment.ticket_id)
        )
        
        # Create new assignment record
        assignment_id = db.execute_insert(
            """
            INSERT INTO ticket_assignments (ticket_id, expert_id, assignment_notes)
            VALUES (?, ?, ?)
            """,
            (assignment.ticket_id, assignment.expert_id, assignment.assignment_notes)
        )
        
        # Update ticket with assignment
        TicketService.assign_ticket(assignment.ticket_id, assignment.expert_id, assignment.assignment_notes)
        
        # Update expert availability if at capacity
        if workload['current_tickets'] + 1 >= workload['max_concurrent_tickets']:
            db.execute_update(
                "UPDATE experts SET availability_status = 'Busy' WHERE expert_id = ?",
                (assignment.expert_id,)
            )
        
        return AssignmentService.get_assignment_by_id(assignment_id)
    
    @staticmethod
    def get_assignment_by_id(assignment_id: int) -> Optional[Dict[str, Any]]:
        """Get a specific assignment by ID"""
        query = """
            SELECT 
                ta.*,
                t.title as ticket_title,
                t.priority as ticket_priority,
                e.name as expert_name
            FROM ticket_assignments ta
            JOIN tickets t ON ta.ticket_id = t.incident_id
            JOIN experts e ON ta.expert_id = e.expert_id
            WHERE ta.assignment_id = ?
        """
        return db.execute_one(query, (assignment_id,))
    
    @staticmethod
    def get_all_assignments(
        page: int = 1,
        page_size: int = 20,
        expert_id: Optional[str] = None,
        active: Optional[bool] = None,
        ticket_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Get paginated assignments with optional filters"""
        base_from = """
            FROM ticket_assignments ta
            JOIN tickets t ON ta.ticket_id = t.incident_id
            JOIN experts e ON ta.expert_id = e.expert_id
        """
        where_clauses: List[str] = []
        params: List[Any] = []

        if expert_id:
            where_clauses.append("ta.expert_id = ?")
            params.append(expert_id)
        if ticket_id:
            where_clauses.append("ta.ticket_id = ?")
            params.append(ticket_id)
        if active is True:
            where_clauses.append("ta.unassigned_date IS NULL")
        elif active is False:
            where_clauses.append("ta.unassigned_date IS NOT NULL")

        where_sql = ""
        if where_clauses:
            where_sql = " WHERE " + " AND ".join(where_clauses)

        count_query = f"SELECT COUNT(*) as total {base_from}{where_sql}"
        total_row = db.execute_one(count_query, tuple(params))
        total = total_row["total"] if total_row and "total" in total_row else 0

        offset = (page - 1) * page_size
        select_query = f"""
            SELECT 
                ta.*,
                t.title as ticket_title,
                t.priority as ticket_priority,
                t.module as ticket_module,
                t.complexity as ticket_complexity,
                e.name as expert_name,
                e.primary_expertise as expert_primary_expertise
            {base_from}{where_sql}
            ORDER BY ta.assigned_date DESC
            LIMIT ? OFFSET ?
        """
        items = db.execute_query(select_query, tuple(params + [page_size, offset]))

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }

    @staticmethod
    def update_assignment(assignment_id: int, assignment_update: AssignmentUpdate) -> Optional[Dict[str, Any]]:
        """Update an existing assignment"""
        # Check if assignment exists
        existing = AssignmentService.get_assignment_by_id(assignment_id)
        if not existing:
            return None
        
        # Build dynamic update query
        update_fields = []
        params = []
        
        if assignment_update.assignment_notes is not None:
            update_fields.append("assignment_notes = ?")
            params.append(assignment_update.assignment_notes)
        
        if assignment_update.unassigned_date is not None:
            update_fields.append("unassigned_date = ?")
            params.append(assignment_update.unassigned_date)
            
            # If unassigning, update the ticket and expert availability
            if assignment_update.unassigned_date:
                TicketService.unassign_ticket(existing['ticket_id'])
                
                # Update expert availability to Available if they were Busy
                expert = ExpertService.get_expert_by_id(existing['expert_id'])
                if expert and expert['availability_status'] == 'Busy':
                    db.execute_update(
                        "UPDATE experts SET availability_status = 'Available' WHERE expert_id = ?",
                        (existing['expert_id'],)
                    )
        
        if not update_fields:
            return existing
        
        params.append(assignment_id)
        query = f"UPDATE ticket_assignments SET {', '.join(update_fields)} WHERE assignment_id = ?"
        
        db.execute_update(query, tuple(params))
        return AssignmentService.get_assignment_by_id(assignment_id)
    
    @staticmethod
    def unassign_ticket(ticket_id: str) -> bool:
        """Unassign a ticket from its current expert"""
        # Get current assignment
        current_assignment = db.execute_one(
            "SELECT * FROM ticket_assignments WHERE ticket_id = ? AND unassigned_date IS NULL",
            (ticket_id,)
        )
        
        if not current_assignment:
            return False
        
        # Mark assignment as unassigned
        db.execute_update(
            "UPDATE ticket_assignments SET unassigned_date = ? WHERE assignment_id = ?",
            (datetime.now().isoformat(), current_assignment['assignment_id'])
        )
        
        # Update ticket
        TicketService.unassign_ticket(ticket_id)
        
        # Update expert availability if they were Busy
        expert = ExpertService.get_expert_by_id(current_assignment['expert_id'])
        if expert and expert['availability_status'] == 'Busy':
            workload = ExpertService.get_expert_workload(current_assignment['expert_id'])
            # Only set to Available if they now have capacity
            if workload['current_tickets'] < workload['max_concurrent_tickets']:
                db.execute_update(
                    "UPDATE experts SET availability_status = 'Available' WHERE expert_id = ?",
                    (current_assignment['expert_id'],)
                )
        
        return True
    
    @staticmethod
    def reassign_ticket(ticket_id: str, new_expert_id: str, notes: Optional[str] = None) -> Dict[str, Any]:
        """Reassign a ticket to a different expert"""
        # Unassign current expert
        AssignmentService.unassign_ticket(ticket_id)
        
        # Create new assignment
        new_assignment = AssignmentCreate(
            ticket_id=ticket_id,
            expert_id=new_expert_id,
            assignment_notes=notes or "Reassigned ticket"
        )
        
        return AssignmentService.create_assignment(new_assignment)
