"""
Service for matching tickets with experts using smart algorithm.
"""
from typing import List, Dict, Any
from models.schemas import ExpertSuggestion
from database import Database


class MatchingService:
    """Service for intelligent expert-ticket matching."""
    
    @staticmethod
    def suggest_experts(ticket_id: int, limit: int = 5) -> List[ExpertSuggestion]:
        """
        Suggest best experts for a ticket based on multiple factors.
        
        Scoring algorithm:
        - Primary expertise match: +50 points
        - Secondary skills match: +20 points
        - Available status: +30 points
        - Low workload (< 50% capacity): +20 points
        - Medium workload (50-80% capacity): +10 points
        - Experience level bonus: Senior +15, Mid-level +10, Junior +5
        
        Args:
            ticket_id: ID of the ticket to match
            limit: Maximum number of suggestions to return
            
        Returns:
            List of expert suggestions sorted by score (descending)
        """
        db = Database()
        
        # Get ticket details
        ticket = db.execute_one(
            """
            SELECT module, category, priority, complexity, status
            FROM tickets
            WHERE incident_id = ?
            """,
            (ticket_id,)
        )
        
        if not ticket:
            return []
        
        # Get all experts with their current workload
        experts_query = """
        SELECT 
            e.expert_id,
            e.name,
            e.email,
            e.primary_expertise,
            e.secondary_skills,
            e.experience_level,
            e.availability_status,
            e.max_concurrent_tickets,
            COALESCE(COUNT(CASE WHEN ta.unassigned_date IS NULL THEN 1 END), 0) as current_tickets
        FROM experts e
        LEFT JOIN ticket_assignments ta ON e.expert_id = ta.expert_id
        GROUP BY e.expert_id
        """
        
        experts = db.execute_query(experts_query)
        
        suggestions = []
        ticket_module = ticket['module'].lower()
        ticket_category = ticket['category'].lower() if ticket['category'] else ''
        
        for expert in experts:
            # Skip experts who are unavailable or on leave
            if expert['availability_status'] in ['on_leave', 'unavailable']:
                continue
            
            # Skip experts at capacity
            current_tickets = expert['current_tickets']
            max_tickets = expert['max_concurrent_tickets']
            if current_tickets >= max_tickets:
                continue
            
            score = 0
            match_reasons = []
            
            # Primary expertise match
            primary_expertise = expert['primary_expertise'].lower()
            if ticket_module in primary_expertise or primary_expertise in ticket_module:
                score += 50
                match_reasons.append(f"Primary expertise in {expert['primary_expertise']}")
            
            # Secondary skills match
            secondary_skills = expert['secondary_skills'].lower() if expert['secondary_skills'] else ''
            if ticket_module in secondary_skills or (ticket_category and ticket_category in secondary_skills):
                score += 20
                match_reasons.append("Secondary skills match")
            
            # Availability bonus
            if expert['availability_status'] == 'available':
                score += 30
                match_reasons.append("Currently available")
            elif expert['availability_status'] == 'busy':
                score += 10
                match_reasons.append("Busy but has capacity")
            
            # Workload bonus (prefer less loaded experts)
            utilization = (current_tickets / max_tickets) * 100 if max_tickets > 0 else 0
            if utilization < 50:
                score += 20
                match_reasons.append(f"Low workload ({current_tickets}/{max_tickets} tickets)")
            elif utilization < 80:
                score += 10
                match_reasons.append(f"Moderate workload ({current_tickets}/{max_tickets} tickets)")
            
            # Experience level bonus
            experience_level = expert['experience_level'].lower()
            if experience_level == 'senior':
                score += 15
                match_reasons.append("Senior level expertise")
            elif experience_level == 'mid-level':
                score += 10
                match_reasons.append("Mid-level expertise")
            elif experience_level == 'junior':
                score += 5
                match_reasons.append("Junior level expertise")
            
            # Only include experts with some match (score > 0)
            if score > 0:
                suggestions.append(ExpertSuggestion(
                    expert_id=expert['expert_id'],
                    name=expert['name'],
                    email=expert['email'],
                    primary_expertise=expert['primary_expertise'],
                    experience_level=expert['experience_level'],
                    current_workload=current_tickets,
                    max_concurrent_tickets=max_tickets,
                    availability_status=expert['availability_status'],
                    match_score=score,
                    match_reason=", ".join(match_reasons)
                ))
        
        # Sort by score (descending) and return top matches
        suggestions.sort(key=lambda x: x.match_score, reverse=True)
        return suggestions[:limit]
    
    @staticmethod
    def get_matching_statistics(ticket_id: int) -> Dict[str, Any]:
        """
        Get statistics about potential matches for a ticket.
        
        Args:
            ticket_id: ID of the ticket
            
        Returns:
            Dictionary with matching statistics
        """
        db = Database()
        
        # Get ticket details
        ticket = db.execute_one(
            "SELECT module, priority, status FROM tickets WHERE incident_id = ?",
            (ticket_id,)
        )
        
        if not ticket:
            return {}
        
        # Get expert statistics
        stats_query = """
        SELECT 
            COUNT(DISTINCT e.expert_id) as total_experts,
            SUM(CASE WHEN e.availability_status = 'available' THEN 1 ELSE 0 END) as available_experts,
            SUM(CASE WHEN e.primary_expertise LIKE ? THEN 1 ELSE 0 END) as primary_match_experts,
            AVG(CASE WHEN ta.unassigned_date IS NULL THEN 1 ELSE 0 END) as avg_workload
        FROM experts e
        LEFT JOIN ticket_assignments ta ON e.expert_id = ta.expert_id
        """
        
        module_pattern = f"%{ticket['module']}%"
        stats = db.execute_one(stats_query, (module_pattern,))
        
        return {
            "ticket_id": ticket_id,
            "ticket_module": ticket['module'],
            "ticket_priority": ticket['priority'],
            "total_experts": stats['total_experts'],
            "available_experts": stats['available_experts'],
            "primary_match_experts": stats['primary_match_experts'],
            "average_workload": round(stats['avg_workload'] or 0, 2)
        }
