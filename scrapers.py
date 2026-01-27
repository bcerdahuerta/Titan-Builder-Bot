"""
Scraping Engine - Strategy Pattern Implementation
Sprint 9: WAF Bypass (Cloudscraper & Safari)
"""

import re
import time
import logging
import random
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, List
from urllib.parse import quote_plus

import cloudscraper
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
    """Abstract Base Class for all scrapers with specific anti-bot techniques"""

    def __init__(self):
        self._curl_session = requests.Session()
        self._cloudscraper = cloudscraper.create_scraper()

    def _get_with_cloudscraper(self, url: str, retries: int = 2) -> Optional[str]:
        """Fetch HTML using cloudscraper to bypass Cloudflare/WAF"""
        for attempt in range(retries + 1):
            try:
                time.sleep(random.uniform(2, 4))
                response = self._cloudscraper.get(url, timeout=30)
                if response.status_code == 200:
                    return response.text
                logger.error(f"Cloudscraper Status {response.status_code} for {url}")
            except Exception as e:
                logger.error(f"Cloudscraper Attempt {attempt + 1} failed: {e}")
        return None

    def _get_with_safari(self, url: str, retries: int = 2) -> Optional[str]:
        """Fetch HTML using curl_cffi with Safari impersonation for Amazon"""
        headers = {
            "Referer": "https://www.google.com/",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Upgrade-Insecure-Requests": "1"
        }
        for attempt in range(retries + 1):
            try:
                time.sleep(random.uniform(2, 5))
                response = self._curl_session.get(
                    url, 
                    headers=headers,
                    impersonate="safari15_5",
                    timeout=30
                )
                if response.status_code == 200:
                    return response.text
                
                if response.status_code == 503:
                    logger.error(f"⛔ Amazon Search Blocked (Status 503) for {url}")
                else:
                    logger.error(f"Safari Request Status {response.status_code} for {url}")
            except Exception as e:
                logger.error(f"Safari Request Attempt {attempt + 1} failed: {e}")
        return None

    @abstractmethod
    def scrape(self, term: str, max_price: float = 99999.0) -> Optional[ScrapedProduct]:
        """Abstract method to scrape a product by search term"""
        pass


class AmazonScraper(BaseScraper):
    """Amazon.com Scraper with Safari Impersonation"""

    def __init__(self):
        super().__init__()
        self.vendor = Vendor.AMAZON

    def scrape(self, term: str, max_price: float = 99999.0) -> Optional[ScrapedProduct]:
        """Scrapes Amazon using Safari camouflage"""
        search_url = f"https://www.amazon.com/s?k={quote_plus(term)}"
        logger.info(f"[AMAZON] Safari Stealth Search: {term}")
        
        html = self._get_with_safari(search_url)
        if not html:
            if "Amazon Search Blocked" in str(logging.lastResort if hasattr(logging, 'lastResort') else ''): 
                # Note: logging.lastResort check is just a placeholder, we already logged the error
                pass
            return None

        soup = BeautifulSoup(html, "html.parser")
        search_results = soup.select("div[data-component-type='s-search-result']")
        
        if not search_results:
            logger.warning("⚠️ Amazon Search Blocked or no results. Try direct links in Manifest.")
            return None

        for result in search_results:
            try:
                # Price extraction
                price = None
                price_selectors = [".a-price-whole", ".a-offscreen"]
                for selector in price_selectors:
                    elem = result.select_one(selector)
                    if elem:
                        text = elem.get_text(strip=True)
                        match = re.search(r"(\d+[\.,]\d+)", text)
                        if match:
                            price = float(match.group(1).replace(",", ""))
                            break
                
                if not price or not (10 < price < max_price):
                    continue

                title_tag = result.select_one("h2") or result.select_one(".a-text-normal")
                title = title_tag.get_text(strip=True) if title_tag else "Unknown Product"

                link_tag = result.select_one("a.a-link-normal")
                url_path = link_tag['href'] if link_tag else ""
                product_url = f"https://www.amazon.com{url_path}" if url_path.startswith("/") else url_path

                logger.info(f"[AMAZON] Found: {title} (${price})")
                return ScrapedProduct(
                    name=title,
                    price=price,
                    currency="USD",
                    url=product_url,
                    vendor=self.vendor,
                    timestamp=datetime.now(),
                )

            except Exception as e:
                continue

        return None


class SicsaScraper(BaseScraper):
    """SICSA Nicaragua Scraper with Cloudscraper Bypass"""

    def __init__(self):
        super().__init__()
        self.vendor = Vendor.SICSA

    def _extract_numeric_price(self, price_text: str) -> Optional[float]:
        clean_text = price_text.replace("C$", "").replace("NIO", "").replace(",", "").replace(" ", "").strip()
        match = re.search(r"(\d+\.?\d*)", clean_text)
        return float(match.group(1)) if match else None

    def scrape(self, term: str, max_price: float = 99999.0) -> Optional[ScrapedProduct]:
        """Scrapes SICSA using Cloudscraper for WAF bypass"""
        search_url = f"https://www.sicsa.com.ni/?s={quote_plus(term)}&post_type=product"
        logger.info(f"[SICSA] WAF Bypass Search: {term}")
        
        html = self._get_with_cloudscraper(search_url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        
        # Iterative Search in Container
        product_cards = soup.select("li.product, div.product-small")
        candidates = []

        for card in product_cards:
            title_tag = card.select_one(".woocommerce-loop-product__title, .name, h2")
            if not title_tag: continue
            
            title = title_tag.get_text(strip=True)
            keywords = term.lower().split()
            
            if any(kw in title.lower() for kw in keywords):
                # Price extraction - support offers
                price_tag = card.select_one("ins .woocommerce-Price-amount") or card.select_one(".woocommerce-Price-amount")
                if price_tag:
                    price_nio = self._extract_numeric_price(price_tag.get_text(strip=True))
                    if price_nio:
                        candidates.append((title, price_nio, card.select_one("a")['href'] if card.select_one("a") else search_url))

        if candidates:
            # Return targeted match (if multiple, we could return the one with best name match, 
            # but for now we take the first found that passed fuzzy match)
            # Sprint 9: "Retorna el precio más alto encontrado que coincida con el término"
            best_match = max(candidates, key=lambda x: x[1])
            title, price_nio, url = best_match
            
            price_usd = (price_nio / EXCHANGE_RATE_NIO_TO_USD) * (1 + SICSA_TAX_RATE)
            logger.info(f"[SICSA] Best Targeted Match: {title} (C${price_nio})")
            
            return ScrapedProduct(
                name=title,
                price=round(price_usd, 2),
                currency="USD",
                url=url,
                vendor=self.vendor,
                timestamp=datetime.now(),
            )

        # Fallback to direct page if title/price found in root
        title_tag = soup.select_one("h1.product_title")
        price_tag = soup.select_one("p.price")
        if title_tag and price_tag:
            price_nio = self._extract_numeric_price(price_tag.get_text(strip=True))
            if price_nio:
                price_usd = (price_nio / EXCHANGE_RATE_NIO_TO_USD) * (1 + SICSA_TAX_RATE)
                return ScrapedProduct(
                    name=title_tag.get_text(strip=True),
                    price=round(price_usd, 2),
                    currency="USD",
                    url=search_url,
                    vendor=self.vendor,
                    timestamp=datetime.now(),
                )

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
    print("🚀 Testing Scrapers Sprint 9 (WAF Bypass)...")
    amazon = ScraperFactory.get_scraper(Vendor.AMAZON)
    print(f"Amazon: {amazon.scrape('RTX 4060')}")
    sicsa = ScraperFactory.get_scraper(Vendor.SICSA)
    print(f"SICSA: {sicsa.scrape('Case Gamer')}")
