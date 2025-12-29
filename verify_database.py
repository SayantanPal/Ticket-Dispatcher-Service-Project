#!/usr/bin/env python3
"""
Verify the Ticket Dispatcher database structure and show sample data.
"""

import sqlite3

def show_table_schema(cursor, table_name):
    """Display the schema of a table."""
    print(f"\n{'=' * 70}")
    print(f"TABLE: {table_name}")
    print('=' * 70)
    
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = cursor.fetchall()
    
    print(f"{'Column':<25} {'Type':<15} {'Not Null':<10} {'Default':<15}")
    print('-' * 70)
    for col in columns:
        col_name = col[1]
        col_type = col[2]
        not_null = "YES" if col[3] else "NO"
        default = col[4] if col[4] else ""
        print(f"{col_name:<25} {col_type:<15} {not_null:<10} {str(default):<15}")

def show_sample_data(cursor):
    """Display sample data from each table."""
    print("\n" + "=" * 70)
    print("SAMPLE DATA")
    print("=" * 70)
    
    # Sample experts with their skills
    print("\n--- Sample Experts ---")
    cursor.execute("""
        SELECT expert_id, name, primary_expertise, secondary_skills, 
               availability_status, max_concurrent_tickets
        FROM experts
        LIMIT 3
    """)
    experts = cursor.fetchall()
    for expert in experts:
        print(f"\n{expert[0]} - {expert[1]}")
        print(f"  Primary: {expert[2]}")
        print(f"  Secondary: {expert[3]}")
        print(f"  Status: {expert[4]} (Max tickets: {expert[5]})")
    
    # Sample tickets with details
    print("\n--- Sample Tickets ---")
    cursor.execute("""
        SELECT incident_id, title, priority, module, complexity, status
        FROM tickets
        LIMIT 3
    """)
    tickets = cursor.fetchall()
    for ticket in tickets:
        print(f"\n{ticket[0]} - {ticket[1]}")
        print(f"  Priority: {ticket[2]} | Module: {ticket[3]}")
        print(f"  Complexity: {ticket[4]} | Status: {ticket[5]}")

def show_potential_matches(cursor):
    """Show potential expert-ticket matches based on module expertise."""
    print("\n" + "=" * 70)
    print("POTENTIAL EXPERT-TICKET MATCHES")
    print("=" * 70)
    
    cursor.execute("""
        SELECT 
            t.incident_id,
            t.title,
            t.module,
            t.priority,
            e.expert_id,
            e.name,
            e.primary_expertise,
            e.availability_status
        FROM tickets t
        JOIN experts e ON (
            t.module = e.primary_expertise 
            OR (',' || e.secondary_skills || ',') LIKE ('%' || t.module || '%')
        )
        WHERE e.availability_status = 'Available'
        AND t.status = 'Open'
        ORDER BY 
            CASE t.priority
                WHEN 'Critical' THEN 1
                WHEN 'High' THEN 2
                WHEN 'Medium' THEN 3
                WHEN 'Low' THEN 4
            END,
            t.incident_id
        LIMIT 10
    """)
    
    matches = cursor.fetchall()
    current_ticket = None
    
    for match in matches:
        ticket_id, title, module, priority, expert_id, expert_name, expertise, status = match
        
        if ticket_id != current_ticket:
            if current_ticket is not None:
                print()
            current_ticket = ticket_id
            print(f"\n{ticket_id} - {title}")
            print(f"  Module: {module} | Priority: {priority}")
            print(f"  Available Experts:")
        
        print(f"    • {expert_id} - {expert_name} ({expertise})")

def show_statistics(cursor):
    """Display database statistics."""
    print("\n" + "=" * 70)
    print("DATABASE STATISTICS")
    print("=" * 70)
    
    # Count by expertise area
    print("\n--- Experts by Primary Expertise ---")
    cursor.execute("""
        SELECT primary_expertise, COUNT(*) as count
        FROM experts
        GROUP BY primary_expertise
        ORDER BY count DESC
    """)
    for row in cursor.fetchall():
        print(f"  {row[0]:<15} : {row[1]}")
    
    # Tickets needing attention
    print("\n--- Open Tickets by Priority ---")
    cursor.execute("""
        SELECT priority, COUNT(*) as count
        FROM tickets
        WHERE status = 'Open'
        GROUP BY priority
        ORDER BY 
            CASE priority
                WHEN 'Critical' THEN 1
                WHEN 'High' THEN 2
                WHEN 'Medium' THEN 3
                WHEN 'Low' THEN 4
            END
    """)
    for row in cursor.fetchall():
        print(f"  {row[0]:<10} : {row[1]}")
    
    # Workload distribution potential
    print("\n--- Expert Availability Summary ---")
    cursor.execute("""
        SELECT 
            availability_status,
            COUNT(*) as expert_count,
            SUM(max_concurrent_tickets) as total_capacity
        FROM experts
        GROUP BY availability_status
    """)
    for row in cursor.fetchall():
        print(f"  {row[0]:<12} : {row[1]} experts (capacity: {row[2]} tickets)")

def main():
    """Main verification function."""
    db_path = 'ticket_dispatcher.db'
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("=" * 70)
        print("TICKET DISPATCHER DATABASE VERIFICATION")
        print("=" * 70)
        
        # Show schemas
        show_table_schema(cursor, 'experts')
        show_table_schema(cursor, 'tickets')
        show_table_schema(cursor, 'ticket_assignments')
        
        # Show sample data
        show_sample_data(cursor)
        
        # Show statistics
        show_statistics(cursor)
        
        # Show potential matches
        show_potential_matches(cursor)
        
        print("\n" + "=" * 70)
        print("Database verification completed successfully!")
        print("=" * 70)
        print(f"\nDatabase file: {db_path}")
        print("You can query the database using: sqlite3 ticket_dispatcher.db")
        
        conn.close()
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
