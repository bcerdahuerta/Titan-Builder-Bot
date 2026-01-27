"""
Core Logic & Orchestration - Build Manager
Sprint 3: Titan Builder Bot
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

from config import SHIPPING_RATE_USD_PER_LB
from models import BuildComponent, ScrapedProduct, Vendor, ComponentType
from scrapers import ScraperFactory

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class ComponentResult:
    """Represents the result of searching for a single component"""

    def __init__(
        self,
        component_type: ComponentType,
        component_name: str,
        found: bool,
        vendor: Optional[Vendor] = None,
        original_price: float = 0.0,
        landed_cost: float = 0.0,
        url: str = "",
        scraped_name: str = "",
        weight_lbs: float = 0.0,
    ):
        self.component_type = component_type
        self.component_name = component_name
        self.found = found
        self.vendor = vendor
        self.original_price = original_price
        self.landed_cost = landed_cost
        self.url = url
        self.scraped_name = scraped_name
        self.weight_lbs = weight_lbs

    def to_dict(self) -> Dict[str, Any]:
        return {
            "component_type": self.component_type.value,
            "component_name": self.component_name,
            "found": self.found,
            "vendor": self.vendor.value if self.vendor else None,
            "original_price_usd": round(self.original_price, 2),
            "landed_cost_usd": round(self.landed_cost, 2),
            "url": self.url,
            "scraped_name": self.scraped_name,
            "weight_lbs": self.weight_lbs,
        }


class DailyQuoteReport:
    """Represents the daily quotation report"""

    def __init__(self):
        self.timestamp: datetime = datetime.now()
        self.components: List[ComponentResult] = []
        self.total_cost: float = 0.0
        self.components_found: int = 0
        self.components_missing: int = 0

    def add_component(self, result: ComponentResult) -> None:
        self.components.append(result)
        if result.found:
            self.total_cost += result.landed_cost
            self.components_found += 1
        else:
            self.components_missing += 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "date": self.timestamp.strftime("%Y-%m-%d"),
            "total_cost_usd": round(self.total_cost, 2),
            "components_found": self.components_found,
            "components_missing": self.components_missing,
            "components": [comp.to_dict() for comp in self.components],
        }


class BuildManager:
    """
    Orchestrates the complete PC build quotation process.
    Loads manifest, searches vendors, calculates costs, and generates reports.
    """

    MANIFEST_FILE = "build_manifest.json"
    HISTORY_FILE = "price_history.json"

    def __init__(self):
        self.components: List[BuildComponent] = []
        self._load_manifest()

    def _load_manifest(self) -> None:
        """Loads and validates the build manifest from JSON"""
        manifest_path = Path(self.MANIFEST_FILE)

        if not manifest_path.exists():
            raise FileNotFoundError(f"Manifest file not found: {self.MANIFEST_FILE}")

        logger.info(f"Loading manifest from {self.MANIFEST_FILE}...")

        with open(manifest_path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)

        # Validate and convert to Pydantic models
        self.components = [BuildComponent(**item) for item in raw_data]
        logger.info(f"Loaded {len(self.components)} components from manifest")

    def _get_component_by_type(self, comp_type: ComponentType) -> Optional[BuildComponent]:
        """Retrieves the original BuildComponent by type"""
        for comp in self.components:
            if comp.component_type == comp_type:
                return comp
        return None

    def _calculate_landed_cost(
        self, product: ScrapedProduct, build_component: BuildComponent
    ) -> float:
        """
        Calculates the final landed cost based on vendor.
        
        Amazon: Price + (Weight * Shipping Rate)
        SICSA: Price (already includes tax conversion)
        """
        if product.vendor == Vendor.AMAZON:
            # Use scraped weight, fallback to default if 0.0
            weight = product.weight_lbs
            if weight == 0.0:
                weight = build_component.default_weight_lbs
                logger.debug(
                    f"Using default weight {weight} lbs for {product.name}"
                )

            shipping_cost = weight * SHIPPING_RATE_USD_PER_LB
            landed_cost = product.price + shipping_cost

            logger.info(
                f"  [Amazon] ${product.price:.2f} + ${shipping_cost:.2f} shipping "
                f"({weight} lbs) = ${landed_cost:.2f}"
            )
            return landed_cost

        elif product.vendor == Vendor.SICSA:
            # SICSA prices already converted to USD with tax
            logger.info(f"  [SICSA] ${product.price:.2f} (local, no shipping)")
            return product.price

        return product.price

    def _search_component(self, component: BuildComponent) -> ComponentResult:
        """
        Searches all preferred vendors for a component and returns the best option.
        """
        logger.info(f"\n{'='*60}")
        logger.info(f"🔍 Searching: {component.component_name}")
        logger.info(f"   Type: {component.component_type.value}")
        logger.info(f"   Vendors: {[v.value for v in component.preferred_vendors]}")
        logger.info(f"   Max Price: ${component.max_price_usd}")

        best_option: Optional[tuple[ScrapedProduct, float]] = None

        for vendor in component.preferred_vendors:
            logger.info(f"\n  → Checking {vendor.value}...")

            try:
                scraper = ScraperFactory.get_scraper(vendor)

                # Try each search term until we find a result
                product: Optional[ScrapedProduct] = None
                for term in component.search_terms:
                    product = scraper.scrape(term, max_price=component.max_price_usd)
                    if product:
                        break

                if not product:
                    logger.warning(f"  ⚠️ No results from {vendor.value}")
                    continue

                # Calculate landed cost
                landed_cost = self._calculate_landed_cost(product, component)

                # Check price cap
                if landed_cost > component.max_price_usd:
                    logger.warning(
                        f"  ⚠️ Price ${landed_cost:.2f} exceeds max ${component.max_price_usd}"
                    )
                    # Still consider it, but log the warning
                    pass

                # Compare with best option
                if best_option is None or landed_cost < best_option[1]:
                    best_option = (product, landed_cost)
                    logger.info(f"  ✅ New best option: ${landed_cost:.2f} from {vendor.value}")

            except Exception as e:
                logger.error(f"  ❌ Error searching {vendor.value}: {e}")
                continue

        # Build result
        if best_option:
            product, landed_cost = best_option
            weight = product.weight_lbs if product.weight_lbs > 0 else component.default_weight_lbs

            return ComponentResult(
                component_type=component.component_type,
                component_name=component.component_name,
                found=True,
                vendor=product.vendor,
                original_price=product.price,
                landed_cost=landed_cost,
                url=product.url,
                scraped_name=product.name,
                weight_lbs=weight,
            )
        else:
            logger.error(f"  ❌ FAILED: No vendor found for {component.component_name}")
            return ComponentResult(
                component_type=component.component_type,
                component_name=component.component_name,
                found=False,
            )

    def _save_to_history(self, report: DailyQuoteReport) -> None:
        """Appends the daily report to the price history file"""
        history_path = Path(self.HISTORY_FILE)

        # Load existing history or create new
        history: List[Dict] = []
        if history_path.exists():
            try:
                with open(history_path, "r", encoding="utf-8") as f:
                    history = json.load(f)
            except json.JSONDecodeError:
                logger.warning("Corrupted history file, starting fresh")
                history = []

        # Append new report
        history.append(report.to_dict())

        # Save updated history
        with open(history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2, ensure_ascii=False)

        logger.info(f"📁 Report saved to {self.HISTORY_FILE}")

    def run_daily_quote(self) -> Dict[str, Any]:
        """
        Executes the complete daily quotation process.
        Returns a structured report dictionary.
        """
        logger.info("\n" + "=" * 60)
        logger.info("🚀 TITAN BUILDER BOT - Daily Quote Process")
        logger.info(f"📅 Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("=" * 60)

        report = DailyQuoteReport()

        # Search each component
        for component in self.components:
            result = self._search_component(component)
            report.add_component(result)

        # Summary
        logger.info("\n" + "=" * 60)
        logger.info("📊 DAILY QUOTE SUMMARY")
        logger.info("=" * 60)

        for comp in report.components:
            status = "✅" if comp.found else "❌"
            if comp.found:
                logger.info(
                    f"{status} {comp.component_type.value}: {comp.scraped_name[:40]}..."
                    f" | {comp.vendor.value} | ${comp.landed_cost:.2f}"
                )
            else:
                logger.info(f"{status} {comp.component_type.value}: NOT FOUND")

        logger.info("-" * 60)
        logger.info(f"💰 TOTAL ESTIMATED COST: ${report.total_cost:.2f} USD")
        logger.info(f"📦 Components Found: {report.components_found}/{len(report.components)}")

        if report.components_missing > 0:
            logger.warning(f"⚠️ Missing Components: {report.components_missing}")

        # Save to history
        self._save_to_history(report)

        return report.to_dict()


# Entry point for direct execution
if __name__ == "__main__":
    try:
        manager = BuildManager()
        result = manager.run_daily_quote()

        print("\n" + "=" * 60)
        print("📄 JSON Report Preview:")
        print("=" * 60)
        print(json.dumps(result, indent=2))

    except FileNotFoundError as e:
        logger.error(f"Configuration error: {e}")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise
