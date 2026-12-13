import os
import socket
import ipaddress
import requests
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from langchain.tools import tool
from tavily import TavilyClient


# ==========================================
# 1. ENVIRONMENT CONFIGURATION
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

# Initialize Tavily only when needed
tavily = None


def get_tavily_client():
    global tavily

    if not TAVILY_API_KEY:
        raise ValueError(
            "TAVILY_API_KEY is missing. Add it to your .env file."
        )

    if tavily is None:
        tavily = TavilyClient(api_key=TAVILY_API_KEY)

    return tavily


# ==========================================
# 2. URL VALIDATION
# ==========================================

def validate_url(url: str) -> bool:
    """Validate URLs and reject local/private network addresses."""

    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            return False

        if not parsed.hostname:
            return False

        if parsed.username or parsed.password:
            return False

        hostname = parsed.hostname.lower()

        if hostname == "localhost" or hostname.endswith(".localhost"):
            return False

        addresses = socket.getaddrinfo(
            hostname,
            None,
            type=socket.SOCK_STREAM
        )

        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])

            if not ip.is_global:
                return False

        return True

    except (ValueError, OSError, socket.gaierror):
        return False


# ==========================================
# 3. WEB SEARCH TOOL
# ==========================================

@tool
def web_search(query: str) -> str:
    """
    Search the internet using Tavily.

    Returns reliable and relevant search results
    containing titles, URLs and content snippets.
    """

    if not query or not query.strip():
        return "Error: Search query cannot be empty."

    try:
        client = get_tavily_client()

        results = client.search(
            query=query.strip(),
            max_results=5,
            search_depth="basic",
            include_answer=False
        )

        search_results = results.get("results", [])

        if not search_results:
            return "No relevant search results found."

        output = []

        for index, result in enumerate(search_results, start=1):

            output.append(
                f"""
SOURCE {index}

Title: {result.get('title', 'Unknown')}

URL: {result.get('url', 'Unavailable')}

Content:
{result.get('content', 'No content available')[:1200]}

Relevance Score:
{result.get('score', 'N/A')}
"""
            )

        return "\n".join(output)

    except Exception as e:
        return f"Web search failed: {str(e)}"


# ==========================================
# 4. WEB SCRAPER TOOL
# ==========================================

@tool
def web_scraper(url: str) -> str:
    """
    Scrape a public web page and extract readable text.

    Input:
        url: Public HTTP or HTTPS webpage URL.

    Returns:
        Page title and cleaned webpage content.
    """

    if not url or not url.strip():
        return "Error: URL cannot be empty."

    url = url.strip()

    if not validate_url(url):
        return "Error: Invalid URL or private network address."

    try:

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
            )
        }

        response = requests.get(
            url,
            headers=headers,
            timeout=15,
            allow_redirects=False,
            stream=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if "text/html" not in content_type:
            return "Error: URL does not contain an HTML webpage."

        # Avoid downloading unnecessarily large pages
        content_length = response.headers.get("Content-Length")

        if content_length and int(content_length) > 5_000_000:
            return "Error: Webpage is too large to scrape."

        html = response.raw.read(5_000_001, decode_content=True)

        if len(html) > 5_000_000:
            return "Error: Webpage exceeds the 5 MB limit."

        soup = BeautifulSoup(html, "html.parser")

        # Extract page title
        title = (
            soup.title.get_text(strip=True)
            if soup.title
            else "Untitled webpage"
        )

        # Remove unnecessary elements
        for tag in soup([
            "script",
            "style",
            "nav",
            "footer",
            "header",
            "aside",
            "noscript",
            "iframe"
        ]):
            tag.decompose()

        # Prefer the main article content
        main_content = (
            soup.find("article")
            or soup.find("main")
            or soup.body
            or soup
        )

        text = main_content.get_text(
            separator=" ",
            strip=True
        )

        # Clean excessive whitespace
        text = " ".join(text.split())

        if not text:
            return "No readable content found on this webpage."

        return f"""
WEBPAGE TITLE:
{title}

SOURCE URL:
{url}

EXTRACTED CONTENT:
{text[:6000]}
"""

    except requests.exceptions.Timeout:
        return "Error: Website took too long to respond."

    except requests.exceptions.ConnectionError:
        return "Error: Could not connect to the website."

    except requests.exceptions.HTTPError as e:
        return f"HTTP Error: {str(e)}"

    except requests.exceptions.RequestException as e:
        return f"Request failed: {str(e)}"

    except Exception as e:
        return f"Scraping failed: {str(e)}"
