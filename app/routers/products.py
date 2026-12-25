
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.core.database import get_db
from app.models.product import Product

router = APIRouter(
    prefix="/products",
    tags=["Products"]
)


class ProductCreate(BaseModel):
    name: str
    price: float
    quantity: int = 0


# CREATE PRODUCT
@router.post("/")
def create_product(data: ProductCreate, db: Session = Depends(get_db)):
    product = Product(
        name=data.name,
        price=data.price,
        quantity=data.quantity
    )

    db.add(product)
    db.commit()
    db.refresh(product)

    return {
        "message": "Product created successfully",
        "product": {
            "id": product.id,
            "name": product.name,
            "price": product.price,
            "quantity": product.quantity
        }
    }


# GET ALL PRODUCTS
@router.get("/")
def get_products(db: Session = Depends(get_db)):
    products = db.query(Product).all()

    return [
        {
            "id": p.id,
            "name": p.name,
            "price": p.price,
            "quantity": p.quantity
        }
        for p in products
    ]


# SEARCH PRODUCT
@router.get("/search/{product_name}")
def search_product(product_name: str, db: Session = Depends(get_db)):
    products = db.query(Product).filter(
        Product.name.ilike(f"%{product_name}%")
    ).all()

    return products


# LOW STOCK ALERT
@router.get("/low-stock")
def low_stock_alert(
    threshold: int = 10,
    db: Session = Depends(get_db)
):
    products = db.query(Product).filter(
        Product.quantity <= threshold
    ).all()

    return {
        "message": "Low stock products",
        "total": len(products),
        "products": [
            {
                "id": p.id,
                "name": p.name,
                "price": p.price,
                "quantity": p.quantity,
                "alert": "Low Stock!"
            }
            for p in products
        ]
    }


# GET PRODUCT BY ID
@router.get("/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(
        Product.id == product_id
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return {
        "id": product.id,
        "name": product.name,
        "price": product.price,
        "quantity": product.quantity
    }


# UPDATE PRODUCT
@router.put("/{product_id}")
def update_product(
    product_id: int,
    data: ProductCreate,
    db: Session = Depends(get_db)
):
    product = db.query(Product).filter(
        Product.id == product_id
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product.name = data.name
    product.price = data.price
    product.quantity = data.quantity

    db.commit()
    db.refresh(product)

    return {"message": "Product updated successfully"}


# DELETE PRODUCT
@router.delete("/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(
        Product.id == product_id
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    db.delete(product)
    db.commit()

    return {"message": "Product deleted successfully"}
