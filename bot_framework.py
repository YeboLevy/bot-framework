"""
╔══════════════════════════════════════════════════════════════════════╗
║                         BOT FRAMEWORK                               ║
║              Reusable base class for automation bots                ║
╚══════════════════════════════════════════════════════════════════════╝

WHAT THIS IS:
    A base class (BaseBot) you inherit from when building new bots.
    It handles all the boring repeated work — email, logging, API calls,
    report saving — so you can focus only on what your bot actually does.

HOW INHERITANCE WORKS:
    Python's inheritance lets one class "extend" another.
    BaseBot provides shared tools. Your bot overrides 3 methods
    to add its own logic.

    Think of BaseBot as a power tool with:
        - A motor (email, HTTP, logging) already built in
        - Three empty slots you must fill in (gather, process, generate)

LIFECYCLE (what happens when you call bot.run()):

    ┌─────────────────────────────────────────────┐
    │  bot.run()                                  │
    │    │                                        │
    │    ├─ 1. gather_data()   ← YOU implement    │
    │    │       Fetch APIs, read files            │
    │    │       Returns: dict of raw data         │
    │    │                                        │
    │    ├─ 2. process_data()  ← YOU implement    │
    │    │       Analyze, score, format            │
    │    │       Returns: dict of results          │
    │    │                                        │
    │    └─ 3. generate_report() ← YOU implement  │
    │            Build email body, summary, etc.   │
    │            Returns: string (the output)      │
    └─────────────────────────────────────────────┘

QUICK START:
    from bot_framework import BaseBot

    class MyBot(BaseBot):
        def gather_data(self):
            data = self.fetch_api("https://api.example.com/data")
            return data

        def process_data(self, raw):
            return {"summary": raw["value"] * 2}

        def generate_report(self, results):
            body = f"<h1>Result: {results['summary']}</h1>"
            self.send_email("My Bot Report", body)
            return body

    if __name__ == "__main__":
        bot = MyBot("my-bot")
        bot.run()
"""

# ── Standard library ────────────────────────────────────────────────────────
import os
import json
import logging
import smtplib
import time
import traceback
from abc import ABC, abstractmethod          # ABC = Abstract Base Class
from datetime import datetime
from pathlib import Path
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any, Optional

# ── Third-party (pip install requests python-dotenv) ────────────────────────
import requests
from dotenv import load_dotenv


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# BASE BOT
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class BaseBot(ABC):
    """
    Abstract base class for all bots.

    WHY ABC (Abstract Base Class)?
        ABC enforces a "contract": any class that inherits BaseBot MUST
        implement gather_data(), process_data(), and generate_report().
        If it doesn't, Python raises an error at startup — catching mistakes
        early rather than at runtime.

    WHAT "ABSTRACT" MEANS:
        abstractmethod = "I declare this method exists but I don't fill it in.
                          Subclasses MUST fill it in."

    Parameters:
        bot_name     : Short identifier, used in logs/filenames (e.g. "surf-bot")
        env_path     : Path to .env file. Defaults to ../bot-framework/.env,
                       then falls back to .env in the current directory.
        reports_dir  : Where to save JSON/text reports. Defaults to ./reports/
    """

    def __init__(
        self,
        bot_name: str,
        env_path: Optional[str] = None,
        reports_dir: Optional[str] = None,
    ):
        self.bot_name = bot_name
        self.started_at = datetime.now()

        # ── Load environment variables ────────────────────────────────────
        # Look for .env in: explicit path → parent dir → current dir
        if env_path:
            load_dotenv(env_path)
        else:
            # Try the bot-framework folder first, then CWD
            parent_env = Path(__file__).parent / ".env"
            load_dotenv(parent_env if parent_env.exists() else ".env")

        # ── Email credentials (from .env) ─────────────────────────────────
        self.email_user     = os.getenv("EMAIL_USER")
        self.email_password = os.getenv("EMAIL_PASSWORD")
        self.email_to       = os.getenv("EMAIL_TO")

        # ── Reports directory ─────────────────────────────────────────────
        self.reports_dir = Path(reports_dir or "reports")
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        # ── Logging ───────────────────────────────────────────────────────
        self._setup_logging()

        self.log(f"Bot '{self.bot_name}' initialised")

    # ─────────────────────────────────────────────────────────────────────────
    # LOGGING
    # ─────────────────────────────────────────────────────────────────────────

    def _setup_logging(self):
        """
        Set up Python's built-in logging module.

        HOW LOGGING WORKS:
            Python's logging module writes messages to destinations ("handlers").
            We use two handlers:
                1. FileHandler   → writes to bot_name.log on disk
                2. StreamHandler → prints to the terminal

            Log levels (lowest → highest severity):
                DEBUG → INFO → WARNING → ERROR → CRITICAL

            Setting level=INFO means DEBUG messages are silently ignored.
        """
        log_file = self.reports_dir.parent / f"{self.bot_name}.log"

        # Create a named logger (avoids conflicts if multiple bots run together)
        self.logger = logging.getLogger(self.bot_name)
        self.logger.setLevel(logging.DEBUG)

        # Avoid duplicate handlers if bot is re-initialised
        if self.logger.handlers:
            self.logger.handlers.clear()

        fmt = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

        # File handler: keep a permanent log on disk
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)

        # Stream handler: show INFO+ in the terminal
        sh = logging.StreamHandler()
        sh.setLevel(logging.INFO)
        sh.setFormatter(fmt)

        self.logger.addHandler(fh)
        self.logger.addHandler(sh)

    def log(self, message: str, level: str = "INFO"):
        """
        Write a log message.

        Usage:
            self.log("Fetching weather data...")
            self.log("API call failed", level="ERROR")
            self.log("Debug detail", level="DEBUG")

        Args:
            message : The message to log.
            level   : "DEBUG" | "INFO" | "WARNING" | "ERROR" | "CRITICAL"
        """
        getattr(self.logger, level.lower(), self.logger.info)(message)

    # ─────────────────────────────────────────────────────────────────────────
    # API FETCHING
    # ─────────────────────────────────────────────────────────────────────────

    def fetch_api(
        self,
        url: str,
        params: Optional[dict] = None,
        method: str = "GET",
        headers: Optional[dict] = None,
        body: Optional[dict] = None,
        retries: int = 3,
        timeout: int = 15,
    ) -> dict:
        """
        Fetch data from any HTTP API with automatic retries.

        WHY RETRIES?
            Networks are unreliable. A request that fails once often succeeds
            on the second try. Exponential backoff (1s, 2s, 4s waits) avoids
            hammering the server when it's struggling.

        Args:
            url     : Full URL, e.g. "https://api.open-meteo.com/v1/forecast"
            params  : Query string params as a dict, e.g. {"latitude": -34.11}
            method  : "GET" (read data) or "POST" (send data). GET is default.
            headers : HTTP headers dict, e.g. {"Authorization": "Bearer TOKEN"}
            body    : JSON body for POST requests (dict).
            retries : How many times to retry on failure. Default 3.
            timeout : Seconds to wait for a response before giving up.

        Returns:
            Parsed JSON as a Python dict.

        Raises:
            requests.HTTPError  if the server returns an error status (4xx/5xx)
            requests.Timeout    if the server doesn't respond in time
            Exception           after all retries are exhausted

        Example:
            data = self.fetch_api(
                "https://api.open-meteo.com/v1/forecast",
                params={"latitude": -33.93, "longitude": 18.42}
            )
        """
        for attempt in range(1, retries + 1):
            try:
                self.log(f"API {method} {url} (attempt {attempt}/{retries})", "DEBUG")

                response = requests.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    json=body,
                    headers=headers or {},
                    timeout=timeout,
                )
                # Raise an exception for 4xx/5xx responses
                response.raise_for_status()

                self.log(f"API OK: {response.status_code} from {url}", "DEBUG")
                return response.json()

            except requests.exceptions.Timeout:
                self.log(f"Request timed out (attempt {attempt})", "WARNING")

            except requests.exceptions.HTTPError as e:
                self.log(f"HTTP error {e.response.status_code}: {e}", "ERROR")
                # Don't retry client errors (4xx) — they won't fix themselves
                if e.response.status_code < 500:
                    raise

            except requests.exceptions.RequestException as e:
                self.log(f"Network error: {e}", "WARNING")

            # Exponential backoff: wait 1s, 2s, 4s between retries
            if attempt < retries:
                wait = 2 ** (attempt - 1)
                self.log(f"Retrying in {wait}s...", "DEBUG")
                time.sleep(wait)

        raise Exception(f"API call failed after {retries} attempts: {url}")

    # ─────────────────────────────────────────────────────────────────────────
    # EMAIL
    # ─────────────────────────────────────────────────────────────────────────

    def send_email(
        self,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
        to: Optional[str] = None,
    ) -> bool:
        """
        Send an HTML email via Gmail SMTP.

        WHY TWO BODY FORMATS (html + text)?
            Some email clients (older Outlook, plain-text readers) don't render
            HTML. MIME "alternative" attaches both versions; the client picks
            the best one it supports.

        SETUP REQUIRED:
            Your .env file must contain:
                EMAIL_USER=you@gmail.com
                EMAIL_PASSWORD=your-app-password   ← NOT your Gmail password!
                EMAIL_TO=recipient@example.com

            Get a Gmail App Password at:
            https://myaccount.google.com/apppasswords

        Args:
            subject   : Email subject line.
            html_body : The HTML content (can include <h1>, <p>, <table> etc).
            text_body : Plain text fallback. Auto-generated if omitted.
            to        : Recipient address. Defaults to EMAIL_TO from .env.

        Returns:
            True if sent successfully, False if credentials missing or send fails.

        Example:
            self.send_email(
                subject="Morning Briefing",
                html_body="<h1>Good morning!</h1><p>Here's today's update...</p>"
            )
        """
        recipient = to or self.email_to

        # Guard: check credentials are present
        if not all([self.email_user, self.email_password, recipient]):
            self.log(
                "Email not sent: EMAIL_USER / EMAIL_PASSWORD / EMAIL_TO missing from .env",
                "WARNING"
            )
            return False

        # If no plain text provided, strip HTML tags as a simple fallback
        if not text_body:
            import re
            text_body = re.sub(r"<[^>]+>", "", html_body)

        try:
            # MIMEMultipart('alternative') = container for html + text versions
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"]    = self.email_user
            msg["To"]      = recipient

            # Attach text first, HTML second.
            # Email clients use the LAST part they understand → HTML preferred.
            msg.attach(MIMEText(text_body, "plain"))
            msg.attach(MIMEText(html_body, "html"))

            # SMTP = Simple Mail Transfer Protocol
            # Port 587 with STARTTLS = modern, secure way to send via Gmail
            with smtplib.SMTP("smtp.gmail.com", 587) as server:
                server.starttls()                          # Upgrade to encrypted
                server.login(self.email_user, self.email_password)
                server.send_message(msg)

            self.log(f"Email sent: '{subject}' → {recipient}")
            return True

        except Exception as e:
            self.log(f"Email failed: {e}", "ERROR")
            return False

    # ─────────────────────────────────────────────────────────────────────────
    # REPORT SAVING
    # ─────────────────────────────────────────────────────────────────────────

    def save_report(
        self,
        data: Any,
        filename: Optional[str] = None,
        fmt: str = "json",
    ) -> Path:
        """
        Save data to a file in the reports directory.

        WHY SAVE REPORTS?
            - Debugging: see exactly what the bot generated
            - Auditing: check what was sent on any given day
            - Feeding other systems: another script can read the JSON

        Args:
            data     : The data to save. A dict → JSON. Anything else → text.
            filename : Optional filename (without extension).
                       Defaults to "bot_name_YYYY-MM-DD_HHMMSS"
            fmt      : "json" or "txt"

        Returns:
            Path to the saved file.

        Example:
            path = self.save_report({"score": 87, "conditions": "epic"})
            self.log(f"Report saved to {path}")
        """
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        name  = filename or f"{self.bot_name}_{stamp}"
        ext   = "json" if fmt == "json" else "txt"
        path  = self.reports_dir / f"{name}.{ext}"

        with open(path, "w", encoding="utf-8") as f:
            if fmt == "json":
                json.dump(data, f, indent=2, default=str)
            else:
                f.write(str(data))

        self.log(f"Report saved → {path}")
        return path

    # ─────────────────────────────────────────────────────────────────────────
    # SCHEDULING HELPERS
    # ─────────────────────────────────────────────────────────────────────────

    def should_send_today(self, days: list) -> bool:
        """
        Check whether today is one of the specified weekdays.

        WHY THIS EXISTS:
            launchd runs your script daily, but you might only want emails
            on certain days. This lets the script decide — no need to change
            the plist when requirements change.

        Args:
            days : List of weekday numbers.
                   Monday=0, Tuesday=1, ..., Sunday=6
                   (Same as Python's datetime.weekday())

        Returns:
            True if today is in the list, False otherwise.

        Example:
            # Email only on Sunday, Wednesday, Friday
            if self.should_send_today([6, 2, 4]):
                self.send_email(...)

            # Email every weekday
            if self.should_send_today([0, 1, 2, 3, 4]):
                self.send_email(...)
        """
        return datetime.now().weekday() in days

    def elapsed_seconds(self) -> float:
        """Return seconds since this bot was initialised."""
        return (datetime.now() - self.started_at).total_seconds()

    # ─────────────────────────────────────────────────────────────────────────
    # EMAIL BUILDER HELPER
    # ─────────────────────────────────────────────────────────────────────────

    def build_email_html(
        self,
        title: str,
        sections: list,
        accent_color: str = "#0077b6",
    ) -> str:
        """
        Build a clean, styled HTML email from a list of sections.

        WHY A BUILDER?
            Writing raw HTML email is painful. This helper gives you
            consistently styled emails without repeating boilerplate.

        Args:
            title         : Email header title text.
            sections      : List of section dicts. Each can have:
                              {"heading": "Section Title", "content": "HTML or text"}
                              {"table": [{"col": "val", ...}, ...]}   ← data table
                              {"alert": "Some important message"}
            accent_color  : Hex color for the header bar.

        Returns:
            Complete HTML string ready to pass to send_email().

        Example:
            html = self.build_email_html(
                title="🌤 Morning Briefing",
                sections=[
                    {"heading": "Weather", "content": "Sunny, 22°C"},
                    {"alert": "⚡ Load shedding Stage 2 today"},
                    {"table": [{"Time": "06:00", "Temp": "18°C"}]},
                ]
            )
            self.send_email("Morning Briefing", html)
        """
        generated = datetime.now().strftime("%A, %d %B %Y at %H:%M")

        # ── Outer shell ────────────────────────────────────────────────────
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="UTF-8">
          <meta name="viewport" content="width=device-width, initial-scale=1.0">
          <style>
            body {{ font-family: 'Courier New', monospace; background:#f5f5f5; padding:20px; margin:0; }}
            .wrap {{ background:white; max-width:700px; margin:0 auto; border-radius:10px;
                     box-shadow:0 4px 20px rgba(0,0,0,0.08); overflow:hidden; }}
            .hdr  {{ background:{accent_color}; color:white; padding:28px 32px; }}
            .hdr h1 {{ margin:0; font-size:24px; letter-spacing:-0.5px; }}
            .hdr p  {{ margin:6px 0 0; opacity:0.8; font-size:13px; }}
            .body {{ padding:28px 32px; }}
            h2    {{ font-size:16px; font-weight:bold; color:#1a1a2e;
                     border-bottom:2px solid {accent_color}; padding-bottom:8px;
                     margin:28px 0 16px; }}
            h2:first-child {{ margin-top:0; }}
            p     {{ color:#444; line-height:1.6; margin:8px 0; font-size:14px; }}
            .alert {{ background:#fff3cd; border-left:4px solid #ffc107;
                      padding:12px 16px; border-radius:4px; margin:16px 0;
                      font-size:14px; color:#333; }}
            table {{ width:100%; border-collapse:collapse; margin:12px 0; font-size:13px; }}
            th    {{ background:{accent_color}; color:white; padding:10px 12px; text-align:left; }}
            td    {{ padding:9px 12px; border-bottom:1px solid #f0f0f0; color:#333; }}
            tr:nth-child(even) td {{ background:#f9f9f9; }}
            .foot {{ text-align:center; color:#aaa; font-size:11px;
                     padding:16px; border-top:1px solid #f0f0f0; }}
          </style>
        </head>
        <body>
          <div class="wrap">
            <div class="hdr">
              <h1>{title}</h1>
              <p>Generated {generated}</p>
            </div>
            <div class="body">
        """

        # ── Render each section ────────────────────────────────────────────
        for section in sections:
            if "heading" in section:
                html += f'<h2>{section["heading"]}</h2>\n'

            if "content" in section:
                content = section["content"]
                # If content looks like plain text (no < tags), wrap in <p>
                if "<" not in content:
                    html += f'<p>{content}</p>\n'
                else:
                    html += content + "\n"

            if "alert" in section:
                html += f'<div class="alert">{section["alert"]}</div>\n'

            if "table" in section:
                rows = section["table"]
                if rows:
                    cols = list(rows[0].keys())
                    html += "<table>\n<tr>"
                    html += "".join(f"<th>{c}</th>" for c in cols)
                    html += "</tr>\n"
                    for row in rows:
                        html += "<tr>"
                        html += "".join(f"<td>{row.get(c, '')}</td>" for c in cols)
                        html += "</tr>\n"
                    html += "</table>\n"

        # ── Footer ─────────────────────────────────────────────────────────
        html += f"""
            </div>
            <div class="foot">
              Generated by {self.bot_name} · Bot Framework
            </div>
          </div>
        </body>
        </html>
        """

        return html

    # ─────────────────────────────────────────────────────────────────────────
    # ABSTRACT METHODS — YOU MUST IMPLEMENT THESE IN YOUR BOT
    # ─────────────────────────────────────────────────────────────────────────

    @abstractmethod
    def gather_data(self) -> dict:
        """
        Step 1: Fetch all raw data your bot needs.

        WHAT TO DO HERE:
            - Call self.fetch_api() to get data from the internet
            - Read local files if needed
            - Return everything as a dict for process_data() to use

        Returns:
            dict of raw data (whatever shape makes sense for your bot)

        Example:
            def gather_data(self):
                weather = self.fetch_api("https://api.open-meteo.com/...", params={...})
                news    = self.fetch_api("https://newsapi.org/...", params={...})
                return {"weather": weather, "news": news}
        """
        ...

    @abstractmethod
    def process_data(self, raw_data: dict) -> dict:
        """
        Step 2: Analyse and structure the raw data.

        WHAT TO DO HERE:
            - Parse API responses into useful values
            - Calculate scores, averages, rankings
            - Format numbers, dates, units
            - Return clean structured data for generate_report()

        Args:
            raw_data : Whatever gather_data() returned.

        Returns:
            dict of processed, human-readable results.

        Example:
            def process_data(self, raw):
                temps = raw["weather"]["hourly"]["temperature_2m"]
                return {
                    "avg_temp":  sum(temps) / len(temps),
                    "max_temp":  max(temps),
                    "feels_like": "hot" if max(temps) > 30 else "mild",
                }
        """
        ...

    @abstractmethod
    def generate_report(self, results: dict) -> str:
        """
        Step 3: Turn processed data into final output.

        WHAT TO DO HERE:
            - Build an HTML email with self.build_email_html()
            - Call self.send_email() if today is a send day
            - Call self.save_report() to archive the results
            - Print a summary to the terminal

        Args:
            results : Whatever process_data() returned.

        Returns:
            String summary (shown in logs and returned from run()).

        Example:
            def generate_report(self, results):
                html = self.build_email_html("Weather", [
                    {"heading": "Today", "content": f"{results['max_temp']}°C"}
                ])
                self.send_email("Daily Weather", html)
                self.save_report(results)
                return f"Max temp today: {results['max_temp']}°C"
        """
        ...

    # ─────────────────────────────────────────────────────────────────────────
    # RUNNER — orchestrates the full lifecycle
    # ─────────────────────────────────────────────────────────────────────────

    def run(self) -> bool:
        """
        Execute the full bot lifecycle: gather → process → generate.

        This is the one method you call to run the bot. It wraps the three
        lifecycle steps in error handling so a crash in one step is logged
        cleanly rather than printing a raw stack trace.

        Returns:
            True if the bot completed successfully.
            False if any step raised an exception.

        Example:
            bot = MyBot("my-bot")
            success = bot.run()
            if not success:
                print("Bot failed — check the log file")
        """
        self.log(f"{'='*50}")
        self.log(f"Starting {self.bot_name}")
        self.log(f"{'='*50}")

        try:
            # Step 1
            self.log("Step 1/3: Gathering data...")
            raw = self.gather_data()
            self.log("Data gathered OK", "DEBUG")

            # Step 2
            self.log("Step 2/3: Processing data...")
            results = self.process_data(raw)
            self.log("Data processed OK", "DEBUG")

            # Step 3
            self.log("Step 3/3: Generating report...")
            summary = self.generate_report(results)
            self.log("Report generated OK", "DEBUG")

            elapsed = self.elapsed_seconds()
            self.log(f"{'='*50}")
            self.log(f"{self.bot_name} completed in {elapsed:.1f}s ✓")
            self.log(f"{'='*50}")

            if summary:
                print(f"\n{summary}\n")

            return True

        except Exception as e:
            self.log(f"Bot failed: {e}", "ERROR")
            self.log(traceback.format_exc(), "DEBUG")
            return False
