"""
Scraping Engine - Strategy Pattern Implementation
Sprint 7: Scraper Logic Overhaul (Direct Attack)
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
    """Abstract Base Class for all scrapers with evasion techniques"""

    def __init__(self):
        self.session = requests.Session()

    def _get_html(self, url: str, retries: int = 2) -> Optional[str]:
        """Fetch HTML using curl_cffi with browser impersonation"""
        for attempt in range(retries + 1):
            try:
                # Random delay to simulate human behavior
                time.sleep(random.uniform(1, 3))
                
                response = self.session.get(
                    url, 
                    impersonate="chrome110",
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
    """Amazon.com Direct Stealth Scraper"""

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
    """SICSA Nicaragua Scraper with Max Price Logic"""

    def __init__(self):
        super().__init__()
        self.vendor = Vendor.SICSA

    def scrape(self, term: str, max_price: float = 99999.0) -> Optional[ScrapedProduct]:
        """Scrapes SICSA and selects the highest price found in the results/page"""
        search_url = f"{SICSA_BASE_URL}/?s={quote_plus(term)}&post_type=product"
        logger.info(f"[SICSA] Max Price Search: {term}")
        
        html = self._get_html(search_url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        
        # Algorithm: Busca TODOS los elementos de precio posibles y elige el valor numérico más alto
        price_selectors = [".woocommerce-Price-amount", ".price", "ins .amount", "bdi"]
        candidates = []
        
        for selector in price_selectors:
            elems = soup.select(selector)
            for el in elems:
                text = el.get_text(strip=True)
                # Clean: remove C$, NIO, commas, spaces
                clean_text = text.replace("C$", "").replace("NIO", "").replace(",", "").replace(" ", "").strip()
                match = re.search(r"(\d+\.?\d*)", clean_text)
                if match:
                    try:
                        val = float(match.group(1))
                        if val > 0:
                            candidates.append(val)
                    except ValueError:
                        continue

        if not candidates:
            logger.error(f"[SICSA] No price candidates found for {term}")
            return None

        # Pick MAX() as the real price
        price_nio = max(candidates)
        logger.info(f" [DEBUG] SICSA Candidates: {candidates} | Selected Max: {price_nio}")

        # Convert to USD: (Price / rate) * (1 + tax)
        price_usd = (price_nio / EXCHANGE_RATE_NIO_TO_USD) * (1 + SICSA_TAX_RATE)

        # Basic title and URL info
        first_product = soup.select_one(".product")
        if first_product:
            title_tag = first_product.select_one(".woocommerce-loop-product__title") or first_product.select_one("h1") or first_product.select_one("h2")
            title = title_tag.get_text(strip=True) if title_tag else f"Result for {term}"
            link_tag = first_product.select_one("a")
            url = link_tag['href'] if link_tag else search_url
        else:
            title = f"Result for {term}"
            url = search_url

        return ScrapedProduct(
            name=title,
            price=round(price_usd, 2),
            currency="USD",
            url=url,
            weight_lbs=0.0,
            vendor=self.vendor,
            timestamp=datetime.now(),
        )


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
    print("🚀 Testing Scrapers Sprint 7 (Direct Attack)...")
    
    # Test Amazon
    amazon = ScraperFactory.get_scraper(Vendor.AMAZON)
    print(f"Amazon Search Result: {amazon.scrape('RTX 4070')}")

    # Test SICSA
    sicsa = ScraperFactory.get_scraper(Vendor.SICSA)
    print(f"SICSA Search Result: {sicsa.scrape('Ryzen 5 5600')}")
