# Ticket Dispatcher Service API

A FastAPI-based REST API service for managing support tickets, expert assignments, and intelligent ticket routing using a smart matching algorithm.

## Features

- **Ticket Management**: Create, read, update, delete, and filter support tickets
- **Expert Management**: Manage expert profiles, skills, and availability
- **Smart Assignment**: Intelligent expert-ticket matching based on expertise, workload, and availability
- **Assignment History**: Track ticket assignment lifecycle with timestamps
- **Dashboard Analytics**: Comprehensive statistics and utilization metrics
- **Interactive API Documentation**: Auto-generated OpenAPI (Swagger) and ReDoc interfaces

## Technology Stack

- **Framework**: FastAPI 0.104.1
- **Database**: SQLite3 with TEXT-based primary keys
- **Server**: Uvicorn with hot reload
- **Validation**: Pydantic models
- **Architecture**: Service layer pattern

## Database Schema

### Tables

1. **experts**: Expert profiles with skills and availability
   - Primary Key: `expert_id` (TEXT, e.g., "EXP001")
   - Contains: name, email, expertise, experience level, availability status

2. **tickets**: Support incident tickets
   - Primary Key: `incident_id` (TEXT, e.g., "INC001")
   - Contains: title, description, priority, status, module, timestamps

3. **ticket_assignments**: Assignment history with active/inactive tracking
   - Primary Key: `assignment_id` (INTEGER, auto-increment)
   - Foreign Keys: `ticket_id` → tickets, `expert_id` → experts
   - Active assignments identified by: `unassigned_date IS NULL`

## Getting Started

### Prerequisites

- Python 3.8+
- pip package manager

### Installation

1. Clone the repository and navigate to the project directory

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Initialize the database:
```bash
python import_data.py
```

4. Verify database setup:
```bash
python verify_database.py
```

### Running the Server

```bash
python main.py
```

The server will start on `http://localhost:8000` with:
- **API Documentation**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## API Endpoints

### Dashboard & Statistics

#### Get Dashboard Statistics
```http
GET /api/dashboard/stats
```

Returns comprehensive dashboard with:
- Ticket counts by status and priority
- Expert availability and utilization
- Active assignments
- Module distribution
- Top 10 expert utilization percentages

**Example Response:**
```json
{
  "total_tickets": 20,
  "open_tickets": 18,
  "in_progress_tickets": 2,
  "unassigned_tickets": 19,
  "critical_tickets": 4,
  "total_experts": 20,
  "available_experts": 17,
  "active_assignments": 1,
  "expert_utilization": [
    {
      "name": "Sarah Chen",
      "primary_expertise": "FI",
      "assigned_tickets": 1,
      "max_concurrent_tickets": 3,
      "utilization_percentage": 33.33
    }
  ]
}
```

#### Health Check
```http
GET /api/dashboard/health
```

Returns service status and version information.

### Tickets

#### List Tickets (Paginated)
```http
GET /api/tickets?page=1&page_size=20&status=Open&priority=High&module=FI&assigned_only=false
```

**Query Parameters:**
- `page` (int, default: 1): Page number
- `page_size` (int, default: 20, max: 100): Items per page
- `status` (string, optional): Filter by status (Open, In Progress, Resolved, Closed)
- `priority` (string, optional): Filter by priority (Low, Medium, High, Critical)
- `module` (string, optional): Filter by SAP module
- `assigned_only` (boolean, optional): Show only assigned tickets

**Example Response:**
```json
{
  "items": [
    {
      "incident_id": "INC001",
      "title": "Purchase Order Creation Error",
      "description": "Unable to create PO in MM module",
      "priority": "High",
      "status": "Open",
      "module": "MM",
      "created_at": "2025-12-12 03:38:32",
      "updated_at": "2025-12-12 03:38:32",
      "assigned_to": null
    }
  ],
  "total": 20,
  "page": 1,
  "page_size": 20,
  "pages": 1
}
```

#### Get Single Ticket
```http
GET /api/tickets/{incident_id}
```

Returns detailed ticket information including current assignment.

#### Create Ticket
```http
POST /api/tickets
Content-Type: application/json

{
  "title": "New ticket title",
  "description": "Detailed description",
  "priority": "High",
  "status": "Open",
  "module": "FI"
}
```

#### Update Ticket
```http
PUT /api/tickets/{incident_id}
Content-Type: application/json

{
  "title": "Updated title",
  "status": "In Progress",
  "priority": "Critical"
}
```

#### Delete Ticket
```http
DELETE /api/tickets/{incident_id}
```

Returns 204 No Content on success.

#### Get Ticket Assignment History
```http
GET /api/tickets/{incident_id}/assignments
```

Returns all assignments (active and historical) for a ticket.

#### Assign Ticket to Expert
```http
POST /api/tickets/{incident_id}/assign?expert_id=EXP001
```

Creates a new assignment. Returns 400 if ticket is already assigned.

**Example Response:**
```json
{
  "assignment_id": 1,
  "ticket_id": "INC020",
  "expert_id": "EXP001",
  "assigned_date": "2025-12-12 04:22:45",
  "unassigned_date": null,
  "assignment_notes": null
}
```

#### Unassign Ticket
```http
POST /api/tickets/{incident_id}/unassign
```

Marks the current assignment as inactive by setting `unassigned_date`.

#### Get Expert Suggestions for Ticket
```http
GET /api/tickets/{incident_id}/suggest-experts?limit=5
```

Returns intelligent expert suggestions ranked by match score.

**Scoring Algorithm:**
- Primary expertise match: 50 points
- Secondary skills match: 25 points
- Low workload bonus: up to 20 points
- Availability bonus: 10 points (Available), 5 points (Busy)
- Experience bonus: 10 points (Senior), 5 points (Mid-Level)

**Example Response:**
```json
[
  {
    "expert_id": "EXP002",
    "name": "Michael Rodriguez",
    "primary_expertise": "MM",
    "experience_level": "Senior",
    "availability_status": "Available",
    "current_workload": 1,
    "max_concurrent_tickets": 4,
    "match_score": 85.0,
    "match_reason": "Primary expertise in MM, Low workload (1/4 tickets), Senior level expertise"
  }
]
```

#### Get Matching Statistics
```http
GET /api/tickets/{incident_id}/matching-stats
```

Returns detailed statistics about potential expert matches.

### Experts

#### List Experts (Paginated)
```http
GET /api/experts?page=1&page_size=20&expertise=FI&availability=Available&max_workload=3
```

**Query Parameters:**
- `page` (int, default: 1): Page number
- `page_size` (int, default: 20, max: 100): Items per page
- `expertise` (string, optional): Filter by primary expertise
- `availability` (string, optional): Filter by availability status
- `max_workload` (int, optional): Filter by maximum concurrent tickets

#### Get Single Expert
```http
GET /api/experts/{expert_id}
```

Returns expert profile with current workload information.

#### Create Expert
```http
POST /api/experts
Content-Type: application/json

{
  "expert_id": "EXP021",
  "name": "John Doe",
  "email": "john.doe@company.com",
  "primary_expertise": "FI",
  "secondary_skills": "CO;TR",
  "experience_level": "Senior",
  "availability_status": "Available",
  "max_concurrent_tickets": 3,
  "specialization_notes": "Financial accounting expert"
}
```

#### Update Expert
```http
PUT /api/experts/{expert_id}
Content-Type: application/json

{
  "availability_status": "Busy",
  "max_concurrent_tickets": 2
}
```

#### Delete Expert
```http
DELETE /api/experts/{expert_id}
```

#### Get Expert's Assignments
```http
GET /api/experts/{expert_id}/assignments?active_only=true
```

Returns assignment history for an expert. Use `active_only=true` to see only current assignments.

#### Get Expert Workload
```http
GET /api/experts/{expert_id}/workload
```

Returns current workload statistics:
```json
{
  "expert_id": "EXP001",
  "name": "Sarah Chen",
  "active_assignments": 1,
  "max_concurrent_tickets": 3,
  "utilization_percentage": 33.33,
  "availability_status": "Available"
}
```

### Assignments

#### List All Assignments
```http
GET /api/assignments?active_only=true&expert_id=EXP001&ticket_id=INC001
```

**Query Parameters:**
- `active_only` (boolean, optional): Filter to only active assignments
- `expert_id` (string, optional): Filter by expert
- `ticket_id` (string, optional): Filter by ticket

#### Get Assignment Details
```http
GET /api/assignments/{assignment_id}
```

#### Update Assignment
```http
PUT /api/assignments/{assignment_id}
Content-Type: application/json

{
  "assignment_notes": "Working on resolution"
}
```

#### Reassign Ticket
```http
POST /api/assignments/{assignment_id}/reassign
Content-Type: application/json

{
  "new_expert_id": "EXP002",
  "reassignment_reason": "Better expertise match"
}
```

Unassigns from current expert and creates new assignment to the new expert.

## Smart Matching Algorithm

The intelligent expert suggestion system scores potential matches based on multiple factors:

### Scoring Components

1. **Expertise Match (0-50 points)**
   - Primary expertise matches ticket module: 50 points
   - Secondary skills match ticket module: 25 points

2. **Workload Score (0-20 points)**
   - Based on current assignments vs. max capacity
   - Formula: `20 * (1 - current_workload / max_capacity)`

3. **Availability Bonus (0-10 points)**
   - Available: 10 points
   - Busy: 5 points
   - Unavailable: 0 points

4. **Experience Bonus (0-10 points)**
   - Senior: 10 points
   - Mid-Level: 5 points
   - Junior: 2 points

### Match Reasons

The system provides human-readable explanations for each suggestion:
- Primary expertise matches
- Secondary skills matches
- Workload status (e.g., "Low workload (1/3 tickets)")
- Experience level
- Availability status

## Data Models

### Ticket Priorities
- Low
- Medium
- High
- Critical

### Ticket Statuses
- Open
- In Progress
- Resolved
- Closed

### Expert Availability Statuses
- Available
- Busy
- Unavailable

### Experience Levels
- Junior
- Mid-Level
- Senior

## Error Handling

The API uses standard HTTP status codes:

- **200 OK**: Successful GET/PUT request
- **201 Created**: Successful POST request
- **204 No Content**: Successful DELETE request
- **400 Bad Request**: Invalid input or business rule violation
- **404 Not Found**: Resource not found
- **422 Unprocessable Entity**: Validation error
- **500 Internal Server Error**: Server error

Error responses include detailed messages:
```json
{
  "detail": "Ticket INC001 is already assigned to expert EXP002. Please unassign first or use the update endpoint."
}
```

## Testing the API

### Using curl

```bash
# Get dashboard stats
curl http://localhost:8000/api/dashboard/stats

# List tickets
curl "http://localhost:8000/api/tickets?page=1&page_size=10"

# Get expert suggestions
curl "http://localhost:8000/api/tickets/INC001/suggest-experts?limit=5"

# Assign ticket
curl -X POST "http://localhost:8000/api/tickets/INC001/assign?expert_id=EXP001"

# Get expert workload
curl http://localhost:8000/api/experts/EXP001/workload
```

### Using the Interactive Docs

Visit http://localhost:8000/docs to:
- Browse all endpoints
- View request/response schemas
- Test endpoints directly from the browser
- See example values

## Database Configuration

The database connection is configured in `config.py`:

```python
DATABASE_PATH = "ticket_dispatcher.db"
```

## Project Structure

```
.
├── main.py                 # FastAPI application entry point
├── config.py              # Configuration settings
├── database.py            # Database connection handler
├── requirements.txt       # Python dependencies
├── schema.sql            # Database schema definition
├── import_data.py        # Data import utility
├── verify_database.py    # Database verification script
├── models/
│   ├── __init__.py
│   └── schemas.py        # Pydantic models
├── services/
│   ├── __init__.py
│   ├── ticket_service.py     # Ticket business logic
│   ├── expert_service.py     # Expert business logic
│   ├── assignment_service.py # Assignment business logic
│   └── matching_service.py   # Smart matching algorithm
├── routers/
│   ├── __init__.py
│   ├── tickets.py        # Ticket endpoints
│   ├── experts.py        # Expert endpoints
│   ├── assignments.py    # Assignment endpoints
│   └── dashboard.py      # Dashboard endpoints
└── input-data/
    ├── expert_database.csv
    └── sample_s4_incidents.csv
```

## Best Practices

1. **Always check assignment status** before creating new assignments
2. **Use the suggest-experts endpoint** to get intelligent recommendations
3. **Monitor expert utilization** through the dashboard to balance workload
4. **Use filters and pagination** for efficient data retrieval
5. **Check the interactive docs** for the latest schema definitions

## Troubleshooting

### Server won't start
- Ensure port 8000 is not in use
- Check that all dependencies are installed: `pip install -r requirements.txt`

### Database errors
- Verify database exists: `ls -la ticket_dispatcher.db`
- Re-initialize if needed: `python import_data.py`

### Assignment failures
- Verify ticket and expert IDs exist
- Check if ticket is already assigned
- Confirm expert availability status

## License

This project is for demonstration purposes.

## MCP Server (FastMCP)

This project includes an MCP server that exposes dispatcher tools over stdio using the FastMCP library. The MCP server wraps the existing REST API and enforces dispatcher rules during matching and assignment.

Tools provided:
- list_open_tickets
- list_available_experts
- match_ticket_to_expert
- validate_assignment_rules
- create_assignment
- auto_dispatch_open_tickets

### Prerequisites
- Ensure the REST API is running (see "Running the Server" above)
- Install dependencies: `pip install -r requirements.txt`

### Environment Variables
- API_BASE_URL: Base URL for the REST API (default: http://localhost:8000/api)
- API_TOKEN: Optional Bearer token for authenticated APIs

### Running the MCP Server
```bash
# Start REST API in one terminal
python main.py

# Start MCP server in another terminal (default base URL matches README)
API_BASE_URL=http://localhost:8000/api python3 mcp_server/server.py
```

The MCP server runs over stdio and will be discoverable by MCP-compatible clients.

### Example MCP Client Configuration (Claude Desktop)
Add the following to your Claude Desktop settings (example):
```json
{
  "mcpServers": {
    "ticket-dispatcher": {
      "command": "python3",
      "args": ["mcp_server/server.py"],
      "env": {
        "API_BASE_URL": "http://localhost:8000/api"
      }
    }
  }
}
```

### Tool Usage Notes
- list_open_tickets: Aggregates open tickets with optional priority/module filters
- list_available_experts: Retrieves experts where availability_status=Available with optional primary_expertise filter
- match_ticket_to_expert: Uses backend suggestion service with rule checks; requires ticket_id
- validate_assignment_rules: Preflight validation for ticket_id + expert_id
- create_assignment: Side-effect that persists an assignment; reason is stored in assignment_notes
- auto_dispatch_open_tickets: Batch dispatcher honoring priority ordering; supports dry_run

## Support

For issues or questions, please refer to the interactive API documentation at http://localhost:8000/docs
