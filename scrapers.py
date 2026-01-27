"""
Scraping Engine - Strategy Pattern Implementation
Sprint 6: Scraper Debug & Fix
"""

import re
import time
import logging
import random
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional
from urllib.parse import quote_plus

from curl_cffi import requests
from duckduckgo_search import DDGS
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

    def _find_product_url(self, query: str, site_filter: str) -> Optional[str]:
        """Discover product URL using DuckDuckGo Search"""
        try:
            search_query = f"{query} site:{site_filter}"
            with DDGS() as ddgs:
                # Use list(ddgs.text(...)) with specific syntax
                results = list(ddgs.text(search_query, max_results=5))
                if not results:
                    logger.warning(f"⚠️ DDG: No results for {query}")
                    return None

                for r in results:
                    link = r.get('href')
                    if link and site_filter in link:
                        logger.info(f"🔍 DDG found link: {link}")
                        return link
            return None
        except Exception as e:
            logger.error(f"❌ DDG Error for {query}: {e}")
            return None

    @abstractmethod
    def scrape(self, term: str) -> Optional[ScrapedProduct]:
        """Abstract method to scrape a product by search term"""
        pass


class AmazonScraper(BaseScraper):
    """Amazon.com Scraper with DDG Fallback Discovery"""

    def __init__(self):
        super().__init__()
        self.vendor = Vendor.AMAZON

    def scrape(self, term: str) -> Optional[ScrapedProduct]:
        """Scrapes Amazon using DuckDuckGo to find the URL first"""
        logger.info(f"[AMAZON] Searching via DDG: {term}")
        
        # 1. Find product URL via DDG
        url = self._find_product_url(term, "amazon.com")
        if not url:
            return None

        # 2. Get HTML
        html = self._get_html(url)
        if not html:
            return None

        # 3. Parse with BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        
        try:
            # Extract Title
            title_tag = soup.select_one("#productTitle") or soup.select_one(".a-size-large")
            title = title_tag.get_text(strip=True) if title_tag else "Unknown Title"

            # Extract Price (Modern Selectors)
            price = None
            price_selectors = [
                "span.a-price-whole",
                "span.a-price span.a-offscreen",
                "#priceblock_ourprice",
                ".a-color-price"
            ]
            
            for selector in price_selectors:
                price_elem = soup.select_one(selector)
                if price_elem:
                    price_text = price_elem.get_text(strip=True)
                    # Find numeric part
                    match = re.search(r"(\d+[\.,]\d+)", price_text)
                    if match:
                        price = float(match.group(1).replace(",", ""))
                        break
            
            if not price:
                # Fallback: search for $ symbol
                text_content = soup.get_text()
                match = re.search(r"\$\s?(\d+[\.,]\d+)", text_content)
                if match:
                    price = float(match.group(1).replace(",", ""))

            if not price or title == "Unknown Title":
                logger.error(f"[AMAZON] Error parsing {url}: Title/Price not found")
                return None

            return ScrapedProduct(
                name=title,
                price=price,
                currency="USD",
                url=url,
                weight_lbs=0.0,
                vendor=self.vendor,
                timestamp=datetime.now(),
            )

        except Exception as e:
            logger.error(f"[AMAZON] Unexpected error parsing {url}: {e}")
            return None


class SicsaScraper(BaseScraper):
    """SICSA Nicaragua Scraper with Direct Search and DDG Fallback"""

    def __init__(self):
        super().__init__()
        self.vendor = Vendor.SICSA

    def scrape(self, term: str) -> Optional[ScrapedProduct]:
        """Scrapes SICSA with direct search and fallback to DDG"""
        logger.info(f"[SICSA] Searching: {term}")
        
        # 1. Try Direct Search
        search_url = f"{SICSA_BASE_URL}/?s={quote_plus(term)}&post_type=product"
        html = self._get_html(search_url)
        url = search_url
        
        # 2. Fallback to DDG if direct search fails or no results
        if not html or "No se encontraron productos" in html:
            logger.info(f"[SICSA] Direct search failed, trying DDG fallback")
            url = self._find_product_url(term, "sicsa.com.ni")
            if url:
                html = self._get_html(url)
        
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        
        try:
            # Detect if it's a search results page or single product
            product_card = soup.select_one(".product")
            if product_card and not soup.select_one("h1.product_title"):
                # Search Results List
                title_tag = product_card.select_one(".woocommerce-loop-product__title") or product_card.select_one("h2")
                price_tag = product_card.select_one("ins .woocommerce-Price-amount") or product_card.select_one(".woocommerce-Price-amount")
                link_tag = product_card.select_one("a")
                if link_tag: url = link_tag['href']
            else:
                # Single Product Page
                title_tag = soup.select_one("h1.product_title") or soup.select_one(".product_title") or soup.select_one("h1")
                price_tag = soup.select_one("ins .woocommerce-Price-amount") or soup.select_one(".woocommerce-Price-amount") or soup.select_one("p.price")

            title = title_tag.get_text(strip=True) if title_tag else "Unknown Title"
            
            if not price_tag:
                logger.error(f"[SICSA] Error parsing {url}: Price not found")
                return None

            # Extract NIO Price
            price_text = price_tag.get_text(strip=True)
            logger.info(f" [DEBUG] Raw Price Text found: {price_text}")
            
            # Clean: remove C$, commas, spaces
            clean_price = price_text.replace("C$", "").replace(",", "").replace(" ", "").strip()
            # Extract only numbers
            match = re.search(r"(\d+\.?\d*)", clean_price)
            if not match:
                return None
            
            price_nio = float(match.group(1))
            
            # Convert to USD: (Price / rate) * (1 + tax)
            price_usd = (price_nio / EXCHANGE_RATE_NIO_TO_USD) * (1 + SICSA_TAX_RATE)

            return ScrapedProduct(
                name=title,
                price=round(price_usd, 2),
                currency="USD",
                url=url,
                weight_lbs=0.0,
                vendor=self.vendor,
                timestamp=datetime.now(),
            )

        except Exception as e:
            logger.error(f"[SICSA] Unexpected error parsing {url}: {e}")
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
    print("Testing Scrapers Sprint 6...")
    
    # Test Amazon
    amazon = ScraperFactory.get_scraper(Vendor.AMAZON)
    print(amazon.scrape("Ryzen 7 5800X"))

    # Test SICSA
    sicsa = ScraperFactory.get_scraper(Vendor.SICSA)
    print(sicsa.scrape("Monitor 24"))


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
    print("Testing Scrapers in Stealth Mode...")
    
    # Test Amazon
    try:
        amazon = ScraperFactory.get_scraper(Vendor.AMAZON)
        res = amazon.scrape("RTX 4060 Ti")
        if res:
            print(f"Amazon Success: {res.name} - ${res.price}")
        else:
            print("Amazon Failed")
    except Exception as e:
        print(f"Amazon Error: {e}")

    # Test SICSA
    try:
        sicsa = ScraperFactory.get_scraper(Vendor.SICSA)
        res = sicsa.scrape("Monitor LG 24")
        if res:
            print(f"SICSA Success: {res.name} - ${res.price}")
        else:
            print("SICSA Failed")
    except Exception as e:
        print(f"SICSA Error: {e}")
