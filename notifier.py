"""
Email Notifier - HTML Report Generation & Email Delivery
Sprint 4: Titan Builder Bot
"""

import json
import logging
import os
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class EmailNotifier:
    """
    Handles HTML report generation and email delivery.
    Compares today vs yesterday prices for trend analysis.
    """

    HISTORY_FILE = "price_history.json"

    def __init__(self):
        self.sender = os.getenv("EMAIL_SENDER")
        self.password = os.getenv("EMAIL_PASSWORD")
        self.recipient = os.getenv("EMAIL_RECIPIENT")

    def _load_history(self) -> list:
        """Loads price history from JSON file"""
        history_path = Path(self.HISTORY_FILE)
        if not history_path.exists():
            return []

        try:
            with open(history_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            logger.warning("Could not parse history file")
            return []

    def _get_price_comparison(self, current_total: float) -> Tuple[Optional[float], Optional[float]]:
        """
        Compares current price with yesterday's price.
        Returns (yesterday_price, difference)
        """
        history = self._load_history()

        if len(history) < 2:
            return None, None

        # Get yesterday's report (second to last)
        yesterday_report = history[-2]
        yesterday_total = yesterday_report.get("total_cost_usd", 0)

        difference = current_total - yesterday_total
        return yesterday_total, difference

    def _get_trend_header(self, difference: Optional[float]) -> str:
        """Generates the trend header HTML based on price change"""
        if difference is None:
            return """
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
                        color: white; padding: 20px; text-align: center; border-radius: 10px;">
                <h2 style="margin: 0;">🚀 TITAN BUILD - First Quote!</h2>
                <p style="margin: 10px 0 0 0; opacity: 0.9;">Initializing price tracking...</p>
            </div>
            """

        if difference < 0:
            # Price went DOWN - GREEN
            savings = abs(difference)
            return f"""
            <div style="background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); 
                        color: white; padding: 20px; text-align: center; border-radius: 10px;">
                <h2 style="margin: 0;">📉 AHORRO: ${savings:.2f} USD</h2>
                <p style="margin: 10px 0 0 0; opacity: 0.9;">¡El precio bajó desde ayer!</p>
            </div>
            """
        elif difference > 0:
            # Price went UP - RED
            return f"""
            <div style="background: linear-gradient(135deg, #eb3349 0%, #f45c43 100%); 
                        color: white; padding: 20px; text-align: center; border-radius: 10px;">
                <h2 style="margin: 0;">📈 SUBIDA: ${difference:.2f} USD</h2>
                <p style="margin: 10px 0 0 0; opacity: 0.9;">El precio subió desde ayer</p>
            </div>
            """
        else:
            # Price stayed the same
            return """
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
                        color: white; padding: 20px; text-align: center; border-radius: 10px;">
                <h2 style="margin: 0;">➡️ SIN CAMBIOS</h2>
                <p style="margin: 10px 0 0 0; opacity: 0.9;">El precio se mantiene estable</p>
            </div>
            """

    def generate_html_body(self, report: Dict[str, Any]) -> str:
        """
        Generates a mobile-friendly HTML email body.
        Includes price trend comparison and component table.
        """
        total_cost = report.get("total_cost_usd", 0)
        components = report.get("components", [])
        date = report.get("date", datetime.now().strftime("%Y-%m-%d"))
        found = report.get("components_found", 0)
        missing = report.get("components_missing", 0)

        # Get price comparison
        _, difference = self._get_price_comparison(total_cost)
        trend_header = self._get_trend_header(difference)

        # Build component rows
        component_rows = ""
        for comp in components:
            url = comp.get("url", "#")
            if comp.get("found"):
                status_icon = "✅"
                vendor = comp.get("vendor", "N/A")
                name = comp.get("scraped_name", comp.get("component_name", "Unknown"))
                original = f"${comp.get('original_price_usd', 0):.2f}"
                landed = f"${comp.get('landed_cost_usd', 0):.2f}"
                vendor_color = "#FF9900" if vendor == "AMAZON" else "#2E86AB"
                
                # Link Wrapper for Name
                comp_display = f"""
                <div style="font-weight: bold; color: #333;">
                    <a href="{url}" style="text-decoration: none; color: #2c3e50;">
                        {comp.get('component_type', 'N/A')} 🔗
                    </a>
                </div>
                <div style="font-size: 11px; color: #666; max-width: 250px; 
                            white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    {name}
                </div>
                """
                
                # Link Wrapper for Vendor Badge
                vendor_display = f"""
                <a href="{url}" style="text-decoration: none;">
                    <span style="background: {vendor_color}; color: white; 
                                 padding: 4px 8px; border-radius: 4px; font-size: 11px; font-weight: bold;">
                        {vendor}
                    </span>
                </a>
                """
            else:
                status_icon = "❌"
                comp_display = f"""
                <div style="color: #999;">{comp.get('component_type', 'N/A')}</div>
                <div style="font-size: 11px; color: #ccc;">No disponible</div>
                """
                vendor_display = f"""
                <span style="background: #eee; color: #999; 
                             padding: 4px 8px; border-radius: 4px; font-size: 11px;">
                    N/A
                </span>
                """
                original = "-"
                landed = "-"

            component_rows += f"""
            <tr style="border-bottom: 1px solid #eee;">
                <td style="padding: 12px 8px;">
                    <table cellpadding="0" cellspacing="0" border="0">
                        <tr>
                            <td style="padding-right: 8px; font-size: 18px;">{status_icon}</td>
                            <td>{comp_display}</td>
                        </tr>
                    </table>
                </td>
                <td style="padding: 12px 8px; text-align: center;">
                    {vendor_display}
                </td>
                <td style="padding: 12px 8px; text-align: right; font-size: 13px; color: #666;">
                    {original}
                </td>
                <td style="padding: 12px 8px; text-align: right; font-weight: bold; font-size: 14px; color: #1a1a2e;">
                    {landed}
                </td>
            </tr>
            """

        # Complete HTML template
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
        </head>
        <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; 
                     background: #f5f5f5; margin: 0; padding: 20px;">
            <div style="max-width: 600px; margin: 0 auto; background: white; 
                        border-radius: 12px; overflow: hidden; box-shadow: 0 4px 6px rgba(0,0,0,0.1);">
                
                <!-- Header -->
                {trend_header}
                
                <!-- Date Badge -->
                <div style="text-align: center; padding: 15px;">
                    <span style="background: #f0f0f0; padding: 8px 16px; border-radius: 20px; 
                                 font-size: 13px; color: #666;">
                        📅 {date}
                    </span>
                </div>
                
                <!-- Total Cost Box -->
                <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                            margin: 0 20px; padding: 25px; border-radius: 10px; text-align: center;">
                    <p style="color: #aaa; margin: 0 0 5px 0; font-size: 14px; text-transform: uppercase;">
                        Costo Total Estimado
                    </p>
                    <h1 style="color: #00d9ff; margin: 0; font-size: 42px; font-weight: bold;">
                        ${total_cost:.2f}
                    </h1>
                    <p style="color: #888; margin: 10px 0 0 0; font-size: 13px;">
                        {found} componentes encontrados • {missing} faltantes
                    </p>
                </div>
                
                <!-- Components Table -->
                <div style="padding: 20px; overflow-x: auto;">
                    <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                        <thead>
                            <tr style="background: #f8f9fa; border-bottom: 2px solid #dee2e6;">
                                <th style="padding: 12px 8px; text-align: left; font-weight: 600; color: #495057;">
                                    Componente
                                </th>
                                <th style="padding: 12px 8px; text-align: center; font-weight: 600; color: #495057;">
                                    Tienda
                                </th>
                                <th style="padding: 12px 8px; text-align: right; font-weight: 600; color: #495057;">
                                    Precio Base
                                </th>
                                <th style="padding: 12px 8px; text-align: right; font-weight: 600; color: #495057;">
                                    Costo Final
                                </th>
                            </tr>
                        </thead>
                        <tbody>
                            {component_rows}
                        </tbody>
                    </table>
                </div>
                
                <!-- Footer -->
                <div style="background: #f8f9fa; padding: 20px; text-align: center; 
                            border-top: 1px solid #eee;">
                    <p style="margin: 0; color: #888; font-size: 12px;">
                        🤖 Generado por <strong>Titan Builder Bot</strong><br>
                        Cotización automática diaria USA + Nicaragua
                    </p>
                </div>
            </div>
        </body>
        </html>
        """

        return html

    def send_report(self, report: Dict[str, Any]) -> bool:
        """
        Sends the HTML report via Gmail SMTP.
        Returns True on success, False on failure.
        """
        if not all([self.sender, self.password, self.recipient]):
            logger.error(
                "Missing email credentials. Set EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_RECIPIENT"
            )
            return False

        total_cost = report.get("total_cost_usd", 0)
        date = report.get("date", datetime.now().strftime("%Y-%m-%d"))

        # Create message
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"Titan Build: ${total_cost:.2f} - {date}"
        msg["From"] = self.sender
        msg["To"] = self.recipient

        # Generate and attach HTML body
        html_body = self.generate_html_body(report)
        msg.attach(MIMEText(html_body, "html"))

        try:
            logger.info(f"📧 Sending email to {self.recipient}...")

            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(self.sender, self.password)
                server.sendmail(self.sender, self.recipient, msg.as_string())

            logger.info("✅ Email sent successfully!")
            return True

        except smtplib.SMTPAuthenticationError:
            logger.error("❌ SMTP Authentication failed. Check EMAIL_PASSWORD (use App Password).")
        except smtplib.SMTPException as e:
            logger.error(f"❌ SMTP Error: {e}")
        except Exception as e:
            logger.error(f"❌ Failed to send email: {e}")

        return False


# Test HTML generation
if __name__ == "__main__":
    # Mock report for testing
    mock_report = {
        "timestamp": datetime.now().isoformat(),
        "date": datetime.now().strftime("%Y-%m-%d"),
        "total_cost_usd": 4250.75,
        "components_found": 7,
        "components_missing": 1,
        "components": [
            {"component_type": "GPU", "found": True, "vendor": "AMAZON", 
             "original_price_usd": 1899.00, "landed_cost_usd": 1940.25},
            {"component_type": "CPU", "found": True, "vendor": "AMAZON",
             "original_price_usd": 549.00, "landed_cost_usd": 556.50},
            {"component_type": "RAM", "found": True, "vendor": "AMAZON",
             "original_price_usd": 389.99, "landed_cost_usd": 393.74},
            {"component_type": "MOTHERBOARD", "found": True, "vendor": "AMAZON",
             "original_price_usd": 299.00, "landed_cost_usd": 332.75},
            {"component_type": "SSD", "found": True, "vendor": "AMAZON",
             "original_price_usd": 169.99, "landed_cost_usd": 171.49},
            {"component_type": "PSU", "found": True, "vendor": "SICSA",
             "original_price_usd": 185.00, "landed_cost_usd": 185.00},
            {"component_type": "CASE", "found": True, "vendor": "SICSA",
             "original_price_usd": 125.00, "landed_cost_usd": 125.00},
            {"component_type": "COOLER", "found": False, "vendor": None,
             "original_price_usd": 0, "landed_cost_usd": 0},
        ]
    }

    notifier = EmailNotifier()
    html = notifier.generate_html_body(mock_report)

    # Save HTML for preview
    with open("test_email.html", "w", encoding="utf-8") as f:
        f.write(html)

    print("[OK] Test email saved to test_email.html")
    print("     Open it in a browser to preview the design!")
