"""
Scraping Engine - Strategy Pattern Implementation
Sprint 8: Precision Targeting (Final Fix)
"""

import re
import time
import logging
import random
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, List
from urllib.parse import quote_plus

from curl_cffi import requests
from bs4 import BeautifulSoup

from config import (
    AMAZON_BASE_URL,
    SICSA_BASE_URL,
    EXCHANGE_RATE_NIO_TO_USD,
    SICSA_TAX_RATE,
)
from models import ScrapedProduct, Vendor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    """Abstract Base Class for all scrapers with modern evasion techniques"""

    def __init__(self):
        self.session = requests.Session()

    def _get_html(self, url: str, retries: int = 2) -> Optional[str]:
        """Fetch HTML using curl_cffi with browser impersonation (Chrome 124)"""
        for attempt in range(retries + 1):
            try:
                # Random delay to simulate human behavior (Increased in Sprint 8)
                delay = random.uniform(2, 5)
                time.sleep(delay)
                
                response = self.session.get(
                    url, 
                    impersonate="chrome124",
                    timeout=30
                )
                
                if response.status_code == 200:
                    return response.text
                
                if response.status_code in [403, 503]:
                    logger.error(f"⛔ Bloqueo detectado en {url} (Status {response.status_code})")
                else:
                    logger.error(f"HTTP Error {response.status_code} for {url}")
                    
            except Exception as e:
                logger.error(f"Attempt {attempt + 1} failed for {url}: {e}")
            
        return None

    @abstractmethod
    def scrape(self, term: str, max_price: float = 99999.0) -> Optional[ScrapedProduct]:
        """Abstract method to scrape a product by search term"""
        pass


class AmazonScraper(BaseScraper):
    """Amazon.com Direct Stealth Scraper with modern cammouflage"""

    def __init__(self):
        super().__init__()
        self.vendor = Vendor.AMAZON

    def scrape(self, term: str, max_price: float = 99999.0) -> Optional[ScrapedProduct]:
        """Scrapes Amazon directly using search URL and stealth requests"""
        search_url = f"https://www.amazon.com/s?k={quote_plus(term)}"
        logger.info(f"[AMAZON] Direct Search: {term}")
        
        html = self._get_html(search_url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        
        # Find all search result cards
        search_results = soup.select("div[data-component-type='s-search-result']")
        
        for result in search_results:
            try:
                # 1. Price extraction (Waterfall)
                price = None
                price_selectors = [".a-price-whole", ".a-offscreen", ".a-color-price"]
                
                for selector in price_selectors:
                    price_elem = result.select_one(selector)
                    if price_elem:
                        price_text = price_elem.get_text(strip=True)
                        match = re.search(r"(\d+[\.,]\d+)", price_text)
                        if match:
                            price = float(match.group(1).replace(",", ""))
                            break
                
                if not price:
                    # Generic fallback in result text
                    text = result.get_text()
                    match = re.search(r"\$\s?(\d+[\.,]\d+)", text)
                    if match:
                        price = float(match.group(1).replace(",", ""))

                # 2. Filter Price: > $10 and < max_price
                if not price or not (10 < price < max_price):
                    continue

                # 3. Title extraction
                title_tag = result.select_one("h2") or result.select_one(".a-text-normal")
                title = title_tag.get_text(strip=True) if title_tag else "Unknown Product"

                # 4. URL extraction
                link_tag = result.select_one("a.a-link-normal")
                url_path = link_tag['href'] if link_tag else ""
                product_url = f"https://www.amazon.com{url_path}" if url_path.startswith("/") else url_path

                logger.info(f"[AMAZON] Found valid product: {title} (${price})")
                
                return ScrapedProduct(
                    name=title,
                    price=price,
                    currency="USD",
                    url=product_url,
                    weight_lbs=0.0,
                    vendor=self.vendor,
                    timestamp=datetime.now(),
                )

            except Exception as e:
                logger.error(f"[AMAZON] Error parsing result card: {e}")
                continue

        logger.warning(f"[AMAZON] No valid products found for: {term}")
        return None


class SicsaScraper(BaseScraper):
    """SICSA Nicaragua Scraper with Precision Targeting"""

    def __init__(self):
        super().__init__()
        self.vendor = Vendor.SICSA

    def _extract_numeric_price(self, price_text: str) -> Optional[float]:
        """Cleans and extracts numeric value from price text"""
        # Clean: remove C$, NIO, commas, spaces
        clean_text = price_text.replace("C$", "").replace("NIO", "").replace(",", "").replace(" ", "").strip()
        match = re.search(r"(\d+\.?\d*)", clean_text)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                return None
        return None

    def scrape(self, term: str, max_price: float = 99999.0) -> Optional[ScrapedProduct]:
        """Scrapes SICSA using iterative container search and fuzzy title validation"""
        search_url = f"{SICSA_BASE_URL}/?s={quote_plus(term)}&post_type=product"
        logger.info(f"[SICSA] Precision Search: {term}")
        
        html = self._get_html(search_url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        
        # 1. Look for product list containers
        containers = soup.select("ul.products, div.products")
        if containers:
            # 2. Iterate over product cards
            product_cards = soup.select("li.product, div.product-small")
            
            for card in product_cards:
                title_tag = card.select_one(".woocommerce-loop-product__title, .name, h2, h3")
                price_tag = card.select_one(".price")
                
                if title_tag and price_tag:
                    title = title_tag.get_text(strip=True)
                    price_text = price_tag.get_text(strip=True)
                    
                    # Fuzzy match check: Are search term keywords in the title?
                    # Example: term "Case" -> title must have "Case" or "Gabinete" (common in Sicsa)
                    # We'll do a simple lowercase check for any keyword in the search term
                    keywords = term.lower().split()
                    if any(kw in title.lower() for kw in keywords):
                        price_nio = self._extract_numeric_price(price_text)
                        
                        if price_nio and price_nio > 0:
                            price_usd = (price_nio / EXCHANGE_RATE_NIO_TO_USD) * (1 + SICSA_TAX_RATE)
                            
                            # URL extraction
                            link_tag = card.select_one("a")
                            product_url = link_tag['href'] if link_tag else search_url
                            
                            logger.info(f"[SICSA] Found targeted product: {title} (C${price_nio})")
                            
                            return ScrapedProduct(
                                name=title,
                                price=round(price_usd, 2),
                                currency="USD",
                                url=product_url,
                                weight_lbs=0.0,
                                vendor=self.vendor,
                                timestamp=datetime.now(),
                            )

        # 3. Fallback: If no list found or no match in list, handle potential direct product page
        title_tag = soup.select_one("h1.product_title")
        price_tag = soup.select_one("p.price")
        
        if title_tag and price_tag:
            title = title_tag.get_text(strip=True)
            price_text = price_tag.get_text(strip=True)
            
            price_nio = self._extract_numeric_price(price_text)
            if price_nio and price_nio > 0:
                price_usd = (price_nio / EXCHANGE_RATE_NIO_TO_USD) * (1 + SICSA_TAX_RATE)
                
                logger.info(f"[SICSA] Found fallback product (Direct Page): {title} (C${price_nio})")
                
                return ScrapedProduct(
                    name=title,
                    price=round(price_usd, 2),
                    currency="USD",
                    url=search_url,
                    weight_lbs=0.0,
                    vendor=self.vendor,
                    timestamp=datetime.now(),
                )

        logger.warning(f"[SICSA] No precision match found for: {term}")
        return None


class ScraperFactory:
    """Factory for creating scraper instances"""

    _scrapers = {
        Vendor.AMAZON: AmazonScraper,
        Vendor.SICSA: SicsaScraper,
    }

    @staticmethod
    def get_scraper(vendor: Vendor) -> BaseScraper:
        scraper_class = ScraperFactory._scrapers.get(vendor)
        if not scraper_class:
            raise ValueError(f"No scraper for vendor: {vendor}")
        return scraper_class()


if __name__ == "__main__":
    # Quick test
    print("🚀 Testing Scrapers Sprint 8 (Precision Targeting)...")
    
    # Test Amazon
    amazon = ScraperFactory.get_scraper(Vendor.AMAZON)
    print(f"Amazon Search Result: {amazon.scrape('RTX 4070')}")

    # Test SICSA
    sicsa = ScraperFactory.get_scraper(Vendor.SICSA)
    print(f"SICSA Search Result: {sicsa.scrape('Ryzen 5 5600')}")
