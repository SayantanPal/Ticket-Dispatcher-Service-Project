"""
Main FastAPI application for Ticket Dispatcher Service.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import uvicorn
from starlette.responses import FileResponse

from config import Config
from routers import tickets, experts, assignments, dashboard


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events.
    """
    # Startup
    print("🚀 Starting Ticket Dispatcher API...")
    print(f"📊 Database: {Config.DATABASE_PATH}")
    print(f"📝 API Docs: http://localhost:8000/docs")
    print(f"📖 ReDoc: http://localhost:8000/redoc")
    yield
    # Shutdown
    print("👋 Shutting down Ticket Dispatcher API...")


# Create FastAPI application
app = FastAPI(
    title=Config.API_TITLE,
    version=Config.API_VERSION,
    description=Config.API_DESCRIPTION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=Config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(tickets.router)
app.include_router(experts.router)
app.include_router(assignments.router)
app.include_router(dashboard.router)


@app.get("/", tags=["Root"])
def root():
    """
    Root endpoint with API information.
    """
    return {
        "service": Config.API_TITLE,
        "version": Config.API_VERSION,
        "description": Config.API_DESCRIPTION,
        "documentation": {
            "swagger_ui": "/docs",
            "redoc": "/redoc",
            "openapi_json": "/openapi.json"
        },
        "endpoints": {
            "tickets": "/api/tickets",
            "experts": "/api/experts",
            "assignments": "/api/assignments",
            "dashboard": "/api/dashboard"
        }
    }


@app.get("/health", tags=["Health"])
def health_check():
    """
    Health check endpoint.
    """
    return {
        "status": "healthy",
        "service": Config.API_TITLE,
        "version": Config.API_VERSION
    }


@app.get("/ui", include_in_schema=False)
def serve_ui():
    return FileResponse("ui/index.html")


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
