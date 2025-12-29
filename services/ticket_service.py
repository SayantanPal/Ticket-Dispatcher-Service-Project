"""
Ticket service - Business logic for ticket operations
"""
from typing import List, Optional, Dict, Any
from datetime import datetime
from database import db
from models.schemas import TicketCreate, TicketUpdate


class TicketService:
    """Service class for ticket operations"""
    
    @staticmethod
    def get_all_tickets(
        status: Optional[str] = None,
        priority: Optional[str] = None,
        module: Optional[str] = None,
        assigned_only: Optional[bool] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        """Get all tickets with optional filtering and pagination"""
        # Build query with filters
        query = "SELECT * FROM tickets WHERE 1=1"
        params = []
        
        if status:
            query += " AND status = ?"
            params.append(status)
        
        if priority:
            query += " AND priority = ?"
            params.append(priority)
        
        if module:
            query += " AND module = ?"
            params.append(module)
        
        if assigned_only is not None:
            if assigned_only:
                query += " AND assigned_expert_id IS NOT NULL"
            else:
                query += " AND assigned_expert_id IS NULL"
        
        # Get total count
        count_query = query.replace("SELECT *", "SELECT COUNT(*)")
        total = db.execute_one(count_query, tuple(params))['COUNT(*)']
        
        # Add pagination
        offset = (page - 1) * page_size
        query += " ORDER BY created_date DESC LIMIT ? OFFSET ?"
        params.extend([page_size, offset])
        
        tickets = db.execute_query(query, tuple(params))
        
        return {
            "items": tickets,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }
    
    @staticmethod
    def get_ticket_by_id(incident_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific ticket by ID"""
        query = "SELECT * FROM tickets WHERE incident_id = ?"
        return db.execute_one(query, (incident_id,))
    
    @staticmethod
    def create_ticket(ticket: TicketCreate) -> Dict[str, Any]:
        """Create a new ticket"""
        # Check if ticket ID already exists
        existing = TicketService.get_ticket_by_id(ticket.incident_id)
        if existing:
            raise ValueError(f"Ticket with ID {ticket.incident_id} already exists")
        
        query = """
            INSERT INTO tickets (
                incident_id, title, description, priority, category,
                module, complexity, created_date, customer_id, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open')
        """
        
        db.execute_insert(query, (
            ticket.incident_id,
            ticket.title,
            ticket.description,
            ticket.priority.value,
            ticket.category,
            ticket.module,
            ticket.complexity.value if ticket.complexity else None,
            ticket.created_date,
            ticket.customer_id
        ))
        
        return TicketService.get_ticket_by_id(ticket.incident_id)
    
    @staticmethod
    def update_ticket(incident_id: str, ticket_update: TicketUpdate) -> Optional[Dict[str, Any]]:
        """Update an existing ticket"""
        # Check if ticket exists
        existing = TicketService.get_ticket_by_id(incident_id)
        if not existing:
            return None
        
        # Build dynamic update query
        update_fields = []
        params = []
        
        if ticket_update.title is not None:
            update_fields.append("title = ?")
            params.append(ticket_update.title)
        
        if ticket_update.description is not None:
            update_fields.append("description = ?")
            params.append(ticket_update.description)
        
        if ticket_update.priority is not None:
            update_fields.append("priority = ?")
            params.append(ticket_update.priority.value)
        
        if ticket_update.category is not None:
            update_fields.append("category = ?")
            params.append(ticket_update.category)
        
        if ticket_update.module is not None:
            update_fields.append("module = ?")
            params.append(ticket_update.module)
        
        if ticket_update.status is not None:
            update_fields.append("status = ?")
            params.append(ticket_update.status.value)
        
        if ticket_update.complexity is not None:
            update_fields.append("complexity = ?")
            params.append(ticket_update.complexity.value)
        
        if ticket_update.customer_id is not None:
            update_fields.append("customer_id = ?")
            params.append(ticket_update.customer_id)
        
        if not update_fields:
            return existing
        
        params.append(incident_id)
        query = f"UPDATE tickets SET {', '.join(update_fields)} WHERE incident_id = ?"
        
        db.execute_update(query, tuple(params))
        return TicketService.get_ticket_by_id(incident_id)
    
    @staticmethod
    def delete_ticket(incident_id: str) -> bool:
        """Delete a ticket"""
        # Check if ticket exists
        existing = TicketService.get_ticket_by_id(incident_id)
        if not existing:
            return False
        
        # Delete associated assignments first
        db.execute_update("DELETE FROM ticket_assignments WHERE ticket_id = ?", (incident_id,))
        
        # Delete ticket
        rows_affected = db.execute_update("DELETE FROM tickets WHERE incident_id = ?", (incident_id,))
        return rows_affected > 0
    
    @staticmethod
    def get_ticket_assignments(incident_id: str) -> List[Dict[str, Any]]:
        """Get all assignment history for a ticket"""
        query = """
            SELECT 
                ta.*,
                e.name as expert_name,
                e.email as expert_email
            FROM ticket_assignments ta
            JOIN experts e ON ta.expert_id = e.expert_id
            WHERE ta.ticket_id = ?
            ORDER BY ta.assigned_date DESC
        """
        return db.execute_query(query, (incident_id,))
    
    @staticmethod
    def assign_ticket(incident_id: str, expert_id: str, notes: Optional[str] = None) -> Dict[str, Any]:
        """Assign a ticket to an expert"""
        # This is called by AssignmentService, but we need to update the ticket
        query = """
            UPDATE tickets 
            SET assigned_expert_id = ?, 
                assigned_date = ?,
                status = CASE 
                    WHEN status = 'Open' THEN 'In Progress'
                    ELSE status
                END
            WHERE incident_id = ?
        """
        db.execute_update(query, (expert_id, datetime.now().isoformat(), incident_id))
        return TicketService.get_ticket_by_id(incident_id)
    
    @staticmethod
    def unassign_ticket(incident_id: str) -> Dict[str, Any]:
        """Unassign a ticket from its expert"""
        query = "UPDATE tickets SET assigned_expert_id = NULL, assigned_date = NULL WHERE incident_id = ?"
        db.execute_update(query, (incident_id,))
        return TicketService.get_ticket_by_id(incident_id)
