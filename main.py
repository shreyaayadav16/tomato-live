
import asyncio
from fastapi import FastAPI, Depends
from app.core.auth import get_current_user
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import engine, Base

# Import models
from app.models.product import Product
from app.models.order import Order
from app.models.rider import Rider
from app.models.offer import Offer
from app.models.dispatch import Dispatch
from app.models.payment_event import PaymentEvent
from app.models.user import User

# Import routers
from app.routers.products import router as products_router
from app.routers.orders import router as orders_router
from app.routers.riders import router as riders_router
from app.routers.offers import router as offers_router
from app.routers.dispatch import router as dispatch_router
from app.routers.payments import router as payments_router
from app.services.offer_worker import offer_worker
from app.routers.eval import router as eval_router 
from app.routers.auth import router as auth_router
# Create database tables
Base.metadata.create_all(bind=engine)

# Create FastAPI application
app = FastAPI(title="Tomato Live API")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Background worker
worker_task = None


@app.on_event("startup")
async def start_offer_worker():
    global worker_task
    worker_task = asyncio.create_task(offer_worker())


@app.on_event("shutdown")
async def stop_offer_worker():
    global worker_task

    if worker_task:
        worker_task.cancel()

        try:
            await worker_task
        except asyncio.CancelledError:
            pass


# Existing frontend routes
app.include_router(products_router)
app.include_router(orders_router)
app.include_router(riders_router)
app.include_router(dispatch_router)
app.include_router(offers_router)


# Challenge API routes
app.include_router(
    orders_router,
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    riders_router,
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    dispatch_router,
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    offers_router,
    prefix="/api",
    dependencies=[Depends(get_current_user)]
)
app.include_router(payments_router, prefix="/api")
app.include_router(eval_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
@app.get("/")
def home():
    return {
        "message": "Welcome to Tomato Live",
        "status": "Running"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/database-check")
def database_check():
    return {
        "message": "Database connected successfully!"
    }
