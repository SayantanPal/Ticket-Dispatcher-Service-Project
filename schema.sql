-- Ticket Dispatcher System Database Schema
-- SQLite Database

-- Table: experts
-- Stores expert information with their skills and availability
CREATE TABLE experts (
    expert_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    primary_expertise TEXT NOT NULL,
    secondary_skills TEXT,
    experience_level TEXT CHECK(experience_level IN ('Senior', 'Mid-Level', 'Junior')),
    availability_status TEXT CHECK(availability_status IN ('Available', 'Busy', 'Unavailable')),
    max_concurrent_tickets INTEGER DEFAULT 3,
    specialization_notes TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Table: tickets
-- Stores incident tickets with optional assignee
CREATE TABLE tickets (
    incident_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    priority TEXT CHECK(priority IN ('Critical', 'High', 'Medium', 'Low')),
    category TEXT,
    module TEXT NOT NULL,
    status TEXT CHECK(status IN ('Open', 'In Progress', 'Resolved', 'Closed')) DEFAULT 'Open',
    complexity TEXT CHECK(complexity IN ('High', 'Medium', 'Low')),
    created_date TEXT NOT NULL,
    customer_id TEXT,
    assigned_expert_id TEXT,
    assigned_date TEXT,
    FOREIGN KEY (assigned_expert_id) REFERENCES experts(expert_id)
);

-- Table: ticket_assignments
-- Tracks history of ticket assignments for audit and reporting
CREATE TABLE ticket_assignments (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    assigned_date TEXT NOT NULL DEFAULT (datetime('now')),
    unassigned_date TEXT,
    assignment_notes TEXT,
    FOREIGN KEY (ticket_id) REFERENCES tickets(incident_id),
    FOREIGN KEY (expert_id) REFERENCES experts(expert_id)
);

-- Indexes for performance optimization
CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_module ON tickets(module);
CREATE INDEX idx_tickets_priority ON tickets(priority);
CREATE INDEX idx_tickets_assigned_expert ON tickets(assigned_expert_id);
CREATE INDEX idx_experts_availability ON experts(availability_status);
CREATE INDEX idx_experts_primary_expertise ON experts(primary_expertise);
CREATE INDEX idx_ticket_assignments_ticket ON ticket_assignments(ticket_id);
CREATE INDEX idx_ticket_assignments_expert ON ticket_assignments(expert_id);
