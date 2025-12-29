"""
Configuration settings for the Ticket Dispatcher API
"""
import os

class Config:
    """Application configuration"""
    
    # Database
    DATABASE_PATH = os.path.join(os.path.dirname(__file__), "ticket_dispatcher.db")
    
    # API Settings
    API_TITLE = "Ticket Dispatcher API"
    API_VERSION = "1.0.0"
    API_DESCRIPTION = """
    REST API for managing support tickets, experts, and assignments.
    
    ## Features
    * Ticket Management - Create, read, update, delete tickets
    * Expert Management - Manage experts and track workload
    * Assignment System - Assign tickets to experts with validation
    * Smart Matching - Get expert suggestions based on expertise and availability
    * Dashboard - View statistics and insights
    """
    
    # CORS Settings
    CORS_ORIGINS = [
        "http://localhost:3000",
        "http://localhost:8080",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8080",
    ]
    
    # Pagination
    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100

config = Config()
