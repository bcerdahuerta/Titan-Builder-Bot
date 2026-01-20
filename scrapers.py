"""
Scraping Engine - Strategy Pattern Implementation
Sprint 2: Titan Builder Bot
"""

import random
import re
import time
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup
from fake_useragent import UserAgent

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
    """Abstract Base Class for all scrapers using Strategy Pattern"""

    def __init__(self):
        self._ua = UserAgent()

    def _get_headers(self) -> dict:
        """Returns headers with a rotating User-Agent"""
        return {
            "User-Agent": self._ua.random,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }

    def _random_delay(self) -> None:
        """Random delay between 1-3 seconds to avoid blocking"""
        delay = random.uniform(1, 3)
        logger.debug(f"Sleeping for {delay:.2f} seconds...")
        time.sleep(delay)

    def _make_request(self, url: str) -> Optional[BeautifulSoup]:
        """Makes an HTTP request with error handling"""
        try:
            self._random_delay()
            response = requests.get(url, headers=self._get_headers(), timeout=15)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except requests.exceptions.Timeout:
            logger.error(f"Timeout while fetching: {url}")
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP error {e.response.status_code} for: {url}")
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed for {url}: {e}")
        return None

    @abstractmethod
    def scrape(self, term: str) -> Optional[ScrapedProduct]:
        """Abstract method to scrape a product by search term"""
        pass


class AmazonScraper(BaseScraper):
    """Amazon.com Scraper Implementation"""

    def __init__(self):
        super().__init__()
        self.base_url = AMAZON_BASE_URL
        self.vendor = Vendor.AMAZON

    def _extract_price(self, soup: BeautifulSoup) -> Optional[float]:
        """Extracts price from Amazon product page or search results"""
        # Try different price selectors
        price_selectors = [
            ".a-price .a-offscreen",
            ".a-price-whole",
            "span.a-price span.a-offscreen",
            "#priceblock_ourprice",
            "#priceblock_dealprice",
            ".a-color-price",
        ]

        for selector in price_selectors:
            price_elem = soup.select_one(selector)
            if price_elem:
                price_text = price_elem.get_text(strip=True)
                # Extract numeric value from price string (e.g., "$1,599.99")
                match = re.search(r"[\$]?([\d,]+\.?\d*)", price_text)
                if match:
                    try:
                        return float(match.group(1).replace(",", ""))
                    except ValueError:
                        continue
        return None

    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        """Extracts product title from Amazon"""
        title_selectors = [
            "span#productTitle",
            "h2 a span",
            "h2.a-size-mini span",
            ".a-text-normal",
        ]

        for selector in title_selectors:
            title_elem = soup.select_one(selector)
            if title_elem:
                title = title_elem.get_text(strip=True)
                if title:
                    return title
        return None

    def _extract_weight(self, soup: BeautifulSoup) -> float:
        """Attempts to extract weight from product details tables"""
        weight_patterns = [
            r"(\d+\.?\d*)\s*(?:pounds?|lbs?)",
            r"(\d+\.?\d*)\s*(?:lb)",
        ]

        # Look in common product detail tables
        table_selectors = [
            "#prodDetTable",
            "#productDetails_techSpec_section_1",
            ".tech-spec-table",
            "#detailBullets_feature_div",
        ]

        for selector in table_selectors:
            table = soup.select_one(selector)
            if table:
                table_text = table.get_text()
                for pattern in weight_patterns:
                    match = re.search(pattern, table_text, re.IGNORECASE)
                    if match:
                        try:
                            return float(match.group(1))
                        except ValueError:
                            continue
        return 0.0

    def scrape(self, term: str) -> Optional[ScrapedProduct]:
        """Scrapes Amazon for a product matching the search term"""
        search_url = f"{self.base_url}/s?k={quote_plus(term)}"
        logger.info(f"[Amazon] Searching: {term}")

        soup = self._make_request(search_url)
        if not soup:
            return None

        # Find first product result
        product_cards = soup.select("div[data-component-type='s-search-result']")
        if not product_cards:
            logger.warning(f"[Amazon] No results found for: {term}")
            return None

        first_product = product_cards[0]

        # Extract data from search result
        title = self._extract_title(first_product)
        price = self._extract_price(first_product)

        if not title or not price:
            logger.warning(f"[Amazon] Could not extract title/price for: {term}")
            return None

        # Try to get product URL for detailed info
        link_elem = first_product.select_one("a.a-link-normal.s-no-outline")
        product_url = self.base_url + link_elem["href"] if link_elem else search_url

        # Try to get weight from product page (optional - may slow down)
        weight = 0.0

        return ScrapedProduct(
            name=title,
            price=price,
            currency="USD",
            url=product_url,
            weight_lbs=weight,
            vendor=self.vendor,
            timestamp=datetime.now(),
        )


class SicsaScraper(BaseScraper):
    """SICSA Nicaragua Scraper Implementation"""

    def __init__(self):
        super().__init__()
        self.base_url = SICSA_BASE_URL
        self.vendor = Vendor.SICSA

    def _extract_price_nio(self, soup: BeautifulSoup) -> Optional[float]:
        """Extracts price in Córdobas (NIO) from SICSA"""
        price_selectors = [
            ".woocommerce-Price-amount",
            ".price ins .woocommerce-Price-amount",
            ".price .woocommerce-Price-amount",
            ".amount",
        ]

        for selector in price_selectors:
            price_elems = soup.select(selector)
            for price_elem in price_elems:
                price_text = price_elem.get_text(strip=True)
                # Look for C$ symbol and extract numeric value
                # Examples: "C$45,000.00", "C$ 45000"
                match = re.search(r"C\$\s*([\d,]+\.?\d*)", price_text)
                if match:
                    try:
                        return float(match.group(1).replace(",", ""))
                    except ValueError:
                        continue
        return None

    def _convert_nio_to_usd(self, price_nio: float) -> float:
        """Converts NIO to USD with SICSA tax rate applied"""
        return (price_nio / EXCHANGE_RATE_NIO_TO_USD) * (1 + SICSA_TAX_RATE)

    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        """Extracts product title from SICSA"""
        title_selectors = [
            ".woocommerce-loop-product__title",
            ".product_title",
            "h2.woocommerce-loop-product__title",
            ".entry-title",
        ]

        for selector in title_selectors:
            title_elem = soup.select_one(selector)
            if title_elem:
                title = title_elem.get_text(strip=True)
                if title:
                    return title
        return None

    def scrape(self, term: str) -> Optional[ScrapedProduct]:
        """Scrapes SICSA for a product matching the search term"""
        search_url = f"{self.base_url}/?s={quote_plus(term)}&post_type=product"
        logger.info(f"[SICSA] Searching: {term}")

        soup = self._make_request(search_url)
        if not soup:
            return None

        # Find product listings
        product_selectors = [
            ".product",
            ".products .product",
            "li.product",
        ]

        products = []
        for selector in product_selectors:
            products = soup.select(selector)
            if products:
                break

        if not products:
            logger.warning(f"[SICSA] No results found for: {term}")
            return None

        # Take first valid result
        for product in products:
            title = self._extract_title(product)
            price_nio = self._extract_price_nio(product)

            if title and price_nio:
                # Convert price to USD with tax
                price_usd = self._convert_nio_to_usd(price_nio)

                # Try to get product URL
                link_elem = product.select_one("a")
                product_url = link_elem["href"] if link_elem else search_url

                logger.info(
                    f"[SICSA] Found: {title} - C${price_nio:.2f} -> ${price_usd:.2f} USD"
                )

                return ScrapedProduct(
                    name=title,
                    price=round(price_usd, 2),
                    currency="USD",
                    url=product_url,
                    weight_lbs=0.0,  # SICSA doesn't typically list weight
                    vendor=self.vendor,
                    timestamp=datetime.now(),
                )

        logger.warning(f"[SICSA] Could not extract valid product for: {term}")
        return None


class ScraperFactory:
    """Factory for creating scraper instances based on Vendor"""

    _scrapers = {
        Vendor.AMAZON: AmazonScraper,
        Vendor.SICSA: SicsaScraper,
    }

    @staticmethod
    def get_scraper(vendor: Vendor) -> BaseScraper:
        """Returns the appropriate scraper instance for the given vendor"""
        scraper_class = ScraperFactory._scrapers.get(vendor)
        if not scraper_class:
            raise ValueError(f"No scraper available for vendor: {vendor}")
        return scraper_class()


# Quick test function
if __name__ == "__main__":
    print("Testing ScraperFactory...")

    # Test Amazon Scraper
    amazon = ScraperFactory.get_scraper(Vendor.AMAZON)
    print(f"Amazon Scraper: {type(amazon).__name__}")

    # Test SICSA Scraper
    sicsa = ScraperFactory.get_scraper(Vendor.SICSA)
    print(f"SICSA Scraper: {type(sicsa).__name__}")

    print("\nScraperFactory tests passed!")
