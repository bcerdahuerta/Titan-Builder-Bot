"""
Main Entry Point - Titan Builder Bot
Sprint 4: Automation Ready

This script is the entry point for GitHub Actions and manual execution.
"""

import logging
import sys
from datetime import datetime

from core import BuildManager
from notifier import EmailNotifier

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger(__name__)


def main() -> int:
    """
    Main execution flow:
    1. Run daily quotation
    2. Send email report
    
    Returns exit code (0 = success, 1 = partial failure, 2 = critical failure)
    """
    logger.info("=" * 60)
    logger.info("🤖 TITAN BUILDER BOT - Starting Daily Run")
    logger.info(f"📅 Timestamp: {datetime.now().isoformat()}")
    logger.info("=" * 60)

    exit_code = 0

    # Step 1: Run the quotation process
    try:
        logger.info("\n📊 Step 1: Running daily quote...")
        manager = BuildManager()
        report = manager.run_daily_quote()

        logger.info(f"✅ Quote completed! Total: ${report.get('total_cost_usd', 0):.2f}")

    except FileNotFoundError as e:
        logger.error(f"❌ Configuration error: {e}")
        logger.error("Make sure build_manifest.json exists in the project root.")
        return 2  # Critical failure

    except Exception as e:
        logger.error(f"❌ Failed to run quotation: {e}")
        return 2  # Critical failure

    # Step 2: Send email notification
    try:
        logger.info("\n📧 Step 2: Sending email report...")
        notifier = EmailNotifier()
        email_sent = notifier.send_report(report)

        if email_sent:
            logger.info("✅ Email report sent successfully!")
        else:
            logger.warning("⚠️ Email not sent (check credentials), but history was saved.")
            exit_code = 1  # Partial failure

    except Exception as e:
        logger.error(f"⚠️ Email notification failed: {e}")
        logger.info("📁 Price history was still saved successfully.")
        exit_code = 1  # Partial failure (don't fail completely)

    # Final summary
    logger.info("\n" + "=" * 60)
    if exit_code == 0:
        logger.info("🎉 TITAN BUILDER BOT - Run completed successfully!")
    elif exit_code == 1:
        logger.info("⚠️ TITAN BUILDER BOT - Run completed with warnings")
    else:
        logger.info("❌ TITAN BUILDER BOT - Run failed")
    logger.info("=" * 60)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
