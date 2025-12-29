"""
Dashboard and statistics API endpoints.
"""
from fastapi import APIRouter
from models.schemas import DashboardStats
from database import Database

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats():
    """
    Get comprehensive dashboard statistics.
    """
    db = Database()
    
    # Get ticket statistics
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
    
    # Get expert statistics
    expert_stats = db.execute_one("""
        SELECT 
            COUNT(*) as total_experts,
            SUM(CASE WHEN availability_status = 'Available' THEN 1 ELSE 0 END) as available_experts,
            SUM(CASE WHEN availability_status = 'Busy' THEN 1 ELSE 0 END) as busy_experts,
            SUM(CASE WHEN availability_status = 'Unavailable' THEN 1 ELSE 0 END) as on_leave_experts
        FROM experts
    """)
    
    # Get assignment statistics
    assignment_stats = db.execute_one("""
        SELECT 
            COUNT(*) as total_assignments,
            COALESCE(SUM(CASE WHEN unassigned_date IS NULL THEN 1 ELSE 0 END), 0) as active_assignments
        FROM ticket_assignments
    """)
    
    # Get tickets by priority
    priority_breakdown = db.execute_query("""
        SELECT priority, COUNT(*) as count
        FROM tickets
        GROUP BY priority
    """)
    tickets_by_priority = {row['priority']: row['count'] for row in priority_breakdown}
    
    # Get tickets by status
    status_breakdown = db.execute_query("""
        SELECT status, COUNT(*) as count
        FROM tickets
        GROUP BY status
    """)
    tickets_by_status = {row['status']: row['count'] for row in status_breakdown}
    
    # Get tickets by module
    module_breakdown = db.execute_query("""
        SELECT module, COUNT(*) as count
        FROM tickets
        GROUP BY module
        ORDER BY count DESC
        LIMIT 10
    """)
    tickets_by_module = {row['module']: row['count'] for row in module_breakdown}
    
    # Get expert utilization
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
    
    expert_utilization_data = [
        {
            "name": row['name'],
            "primary_expertise": row['primary_expertise'],
            "assigned_tickets": row['assigned_tickets'],
            "max_concurrent_tickets": row['max_concurrent_tickets'],
            "utilization_percentage": round(row['utilization'], 2)
        }
        for row in expert_utilization
    ]
    
    # Get unassigned tickets count
    unassigned_tickets = db.execute_one("""
        SELECT COUNT(*) as count
        FROM tickets t
        WHERE NOT EXISTS (
            SELECT 1 FROM ticket_assignments ta
            WHERE ta.ticket_id = t.incident_id
            AND ta.unassigned_date IS NULL
        )
    """)
    
    return DashboardStats(
        total_tickets=ticket_stats['total_tickets'],
        open_tickets=ticket_stats['open_tickets'],
        in_progress_tickets=ticket_stats['in_progress_tickets'],
        resolved_tickets=ticket_stats['resolved_tickets'],
        closed_tickets=ticket_stats['closed_tickets'],
        unassigned_tickets=unassigned_tickets['count'],
        critical_tickets=ticket_stats['critical_tickets'],
        high_priority_tickets=ticket_stats['high_priority_tickets'],
        total_experts=expert_stats['total_experts'],
        available_experts=expert_stats['available_experts'],
        busy_experts=expert_stats['busy_experts'],
        on_leave_experts=expert_stats['on_leave_experts'],
        total_assignments=assignment_stats['total_assignments'],
        active_assignments=assignment_stats['active_assignments'],
        tickets_by_priority=tickets_by_priority,
        tickets_by_status=tickets_by_status,
        tickets_by_module=tickets_by_module,
        expert_utilization=expert_utilization_data
    )


@router.get("/health")
def health_check():
    """
    Basic health check endpoint.
    """
    return {
        "status": "healthy",
        "service": "Ticket Dispatcher API",
        "version": "1.0.0"
    }
