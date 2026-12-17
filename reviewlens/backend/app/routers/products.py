"""Products router: create and list tracked products."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Product
from app.schemas import ProductCreate, ProductRead
from app.services.aggregator import build_product_read


router = APIRouter(prefix="/api/products", tags=["Products"])


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)) -> ProductRead:
    """Create a new product entry for review analysis."""
    name = payload.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Product name cannot be empty.",
        )

    product = Product(name=name, category=payload.category.strip() or "Electronics")
    db.add(product)
    db.commit()
    db.refresh(product)
    return build_product_read(db, product)


@router.get("", response_model=list[ProductRead])
def list_products(db: Session = Depends(get_db)) -> list[ProductRead]:
    """List all products along with review and extracted aspect counts."""
    products = db.query(Product).order_by(Product.id.asc()).all()
    return [build_product_read(db, p) for p in products]


@router.get("/{product_id}", response_model=ProductRead)
def get_product(product_id: int, db: Session = Depends(get_db)) -> ProductRead:
    """Get a single product's summary by ID."""
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")
    return build_product_read(db, product)
