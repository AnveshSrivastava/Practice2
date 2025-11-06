from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# ========== E-COMMERCE MODELS ==========

class Product(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    price: int

class CartItemCreate(BaseModel):
    productId: str
    qty: int

class CartItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    productId: str
    name: str
    qty: int
    price: int

class CartResponse(BaseModel):
    items: List[CartItem]
    total: int

class CheckoutRequest(BaseModel):
    cartItems: List[CartItem]

class Receipt(BaseModel):
    id: str
    total: int
    timestamp: str

class CheckoutResponse(BaseModel):
    receipt: Receipt


# ========== IN-MEMORY DATA STORAGE ==========

# Mock products
PRODUCTS = [
    {"id": "p1", "name": "Vibe Sneakers", "price": 2499},
    {"id": "p2", "name": "Chill Hoodie", "price": 1499},
    {"id": "p3", "name": "Street Tee", "price": 599},
    {"id": "p4", "name": "Denim Jacket", "price": 3299},
    {"id": "p5", "name": "Classic Cap", "price": 299},
    {"id": "p6", "name": "Urban Backpack", "price": 1899},
    {"id": "p7", "name": "Comfort Joggers", "price": 1299},
    {"id": "p8", "name": "Retro Sunglasses", "price": 899},
]

# In-memory cart storage
cart_storage = {}


# ========== E-COMMERCE ROUTES ==========

@api_router.get("/")
async def root():
    return {"message": "Vibe Commerce API"}

@api_router.get("/products", response_model=List[Product])
async def get_products():
    """Get all available products"""
    return PRODUCTS

@api_router.post("/cart", response_model=CartItem)
async def add_to_cart(item: CartItemCreate):
    """Add item to cart or update quantity if exists"""
    product = next((p for p in PRODUCTS if p["id"] == item.productId), None)
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Check if item already exists in cart
    existing_item = next((i for i in cart_storage.values() if i["productId"] == item.productId), None)
    
    if existing_item:
        # Update quantity
        existing_item["qty"] += item.qty
        return CartItem(**existing_item)
    else:
        # Add new item
        cart_item = {
            "id": str(uuid.uuid4()),
            "productId": item.productId,
            "name": product["name"],
            "qty": item.qty,
            "price": product["price"]
        }
        cart_storage[cart_item["id"]] = cart_item
        return CartItem(**cart_item)

@api_router.get("/cart", response_model=CartResponse)
async def get_cart():
    """Get current cart with total"""
    items = list(cart_storage.values())
    total = sum(item["price"] * item["qty"] for item in items)
    return CartResponse(items=items, total=total)

@api_router.delete("/cart/{item_id}", response_model=CartItem)
async def remove_from_cart(item_id: str):
    """Remove item from cart"""
    if item_id not in cart_storage:
        raise HTTPException(status_code=404, detail="Item not found in cart")
    
    removed_item = cart_storage.pop(item_id)
    return CartItem(**removed_item)

@api_router.post("/checkout", response_model=CheckoutResponse)
async def checkout_cart(request: CheckoutRequest):
    """Process checkout and create receipt"""
    total = sum(item.price * item.qty for item in request.cartItems)
    
    receipt = Receipt(
        id=f"REC-{uuid.uuid4().hex[:8].upper()}",
        total=total,
        timestamp=datetime.now(timezone.utc).isoformat()
    )
    
    # Clear the cart after successful checkout
    cart_storage.clear()
    
    return CheckoutResponse(receipt=receipt)

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()