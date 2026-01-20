from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field

class Vendor(str, Enum):
    AMAZON = "AMAZON"
    SICSA = "SICSA"

class ComponentType(str, Enum):
    GPU = "GPU"
    CPU = "CPU"
    RAM = "RAM"
    MOTHERBOARD = "MOTHERBOARD"
    SSD = "SSD"
    PSU = "PSU"
    CASE = "CASE"
    COOLER = "COOLER"

class ScrapedProduct(BaseModel):
    """Representa el resultado crudo de buscar un producto"""
    name: str
    price: float
    currency: str = Field(..., pattern="^(USD|NIO)$")
    url: str
    weight_lbs: float = 0.0
    vendor: Vendor
    timestamp: datetime = Field(default_factory=datetime.now)

class BuildComponent(BaseModel):
    """Representa el criterio de búsqueda para cada pieza de la PC"""
    component_type: ComponentType
    component_name: str
    search_terms: List[str]
    preferred_vendors: List[Vendor]
    max_price_usd: float
    default_weight_lbs: float
