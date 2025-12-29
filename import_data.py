#!/usr/bin/env python3
"""
Import CSV data into the Ticket Dispatcher SQLite database.
"""

import sqlite3
import csv
from datetime import datetime

def import_experts(db_path, csv_path):
    """Import expert data from CSV into the experts table."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    with open(csv_path, 'r', encoding='utf-8') as file:
        csv_reader = csv.DictReader(file)
        
        for row in csv_reader:
            cursor.execute('''
                INSERT INTO experts (
                    expert_id, name, email, primary_expertise, 
                    secondary_skills, experience_level, availability_status,
                    max_concurrent_tickets, specialization_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                row['expert_id'],
                row['name'],
                row['email'],
                row['primary_expertise'],
                row['secondary_skills'],
                row['experience_level'],
                row['availability_status'],
                int(row['max_concurrent_tickets']),
                row['specialization_notes']
            ))
    
    conn.commit()
    count = cursor.execute("SELECT COUNT(*) FROM experts").fetchone()[0]
    conn.close()
    
    return count

def import_tickets(db_path, csv_path):
    """Import ticket data from CSV into the tickets table."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    with open(csv_path, 'r', encoding='utf-8') as file:
        csv_reader = csv.DictReader(file)
        
        for row in csv_reader:
            cursor.execute('''
                INSERT INTO tickets (
                    incident_id, title, description, priority,
                    category, module, status, complexity,
                    created_date, customer_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                row['incident_id'],
                row['title'],
                row['description'],
                row['priority'],
                row['category'],
                row['module'],
                row['status'],
                row['complexity'],
                row['created_date'],
                row['customer_id']
            ))
    
    conn.commit()
    count = cursor.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    conn.close()
    
    return count

def main():
    """Main import function."""
    db_path = 'ticket_dispatcher.db'
    
    print("=" * 60)
    print("Ticket Dispatcher System - Data Import")
    print("=" * 60)
    
    # Import experts
    print("\n[1/2] Importing experts...")
    try:
        expert_count = import_experts(db_path, 'input-data/expert_database.csv')
        print(f"✓ Successfully imported {expert_count} experts")
    except Exception as e:
        print(f"✗ Error importing experts: {e}")
        return
    
    # Import tickets
    print("\n[2/2] Importing tickets...")
    try:
        ticket_count = import_tickets(db_path, 'input-data/sample_s4_incidents.csv')
        print(f"✓ Successfully imported {ticket_count} tickets")
    except Exception as e:
        print(f"✗ Error importing tickets: {e}")
        return
    
    print("\n" + "=" * 60)
    print("Data import completed successfully!")
    print("=" * 60)

if __name__ == "__main__":
    main()
