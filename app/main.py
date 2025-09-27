from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from pydantic import ValidationError

from app.database import connect_to_mongo, close_mongo_connection
from app.routes import students, ml, tenth_standard
from app.services.ml_service import ml_service
from app.config import settings
from app.tasks.streak_notifications import start_streak_notification_task

# New auth router
from app.routes import auth

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await connect_to_mongo()
    
    # Train ML model if not already trained
    try:
        model_info = ml_service.get_model_info()
        if model_info["status"] == "No model trained":
            print("Training ML model...")
            ml_service.train_model()
            print("ML model trained successfully")
    except Exception as e:
        print(f"Error initializing ML model: {e}")
    
    # Start streak notification background task
    start_streak_notification_task()
    
    yield
    
    # Shutdown
    await close_mongo_connection()

app = FastAPI(
    title="Student Dropout Prediction API",
    description="AI-powered system to predict student dropout risk and enable early intervention",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS with comprehensive settings
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_origin_regex="https://dropout-front-.*\\.vercel\\.app",
    expose_headers=["Access-Control-Allow-Origin", "Access-Control-Allow-Credentials"]
)

# Add a middleware to handle CORS headers for all requests
@app.middleware("http")
async def add_cors_headers(request: Request, call_next):
    # Handle preflight requests
    if request.method == "OPTIONS":
        response = JSONResponse(status_code=200, content={"message": "Preflight request successful"})
        response.headers["Access-Control-Allow-Origin"] = request.headers.get("origin", "*")
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "*"
        response.headers["Access-Control-Max-Age"] = "3600"  # Cache preflight for 1 hour
        return response

    # Process the request
    response = await call_next(request)
    
    # Add CORS headers to the response
    origin = request.headers.get("origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
    else:
        response.headers["Access-Control-Allow-Origin"] = "*"
        
    response.headers["Access-Control-Allow-Credentials"] = "true"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "*"
    
    return response

# Exception handlers
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle Pydantic validation errors"""
    error_messages = []
    for error in exc.errors():
        field = " → ".join(str(loc) for loc in error["loc"])
        message = error["msg"]
        error_messages.append(f"{field}: {message}")
    
    return JSONResponse(
        status_code=422,
        content={
            "detail": f"Validation error: {'; '.join(error_messages)}",
            "errors": exc.errors()
        }
    )

@app.exception_handler(ValidationError)
async def pydantic_validation_exception_handler(request: Request, exc: ValidationError):
    """Handle direct Pydantic validation errors"""
    error_messages = []
    for error in exc.errors():
        field = " → ".join(str(loc) for loc in error["loc"])
        message = error["msg"]
        error_messages.append(f"{field}: {message}")
    
    return JSONResponse(
        status_code=422,
        content={
            "detail": f"Validation error: {'; '.join(error_messages)}",
            "errors": exc.errors()
        }
    )

# Include routers
app.include_router(auth.router)
app.include_router(students.router)
app.include_router(ml.router)
app.include_router(tenth_standard.router)

@app.get("/")
async def root():
    return {
        "message": "Student Dropout Prediction API",
        "version": "1.0.0",
        "docs": "/docs",
        "redoc": "/redoc"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "database": "connected",
        "ml_model": ml_service.get_model_info()["status"]
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)