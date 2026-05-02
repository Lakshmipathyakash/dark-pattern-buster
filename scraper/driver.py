import os
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager


def _get_chromedriver_path() -> str:
    """
    webdriver-manager has a bug on Chrome 147 where it returns
    'THIRD_PARTY_NOTICES.chromedriver' instead of the actual binary.
    This function always resolves to the real executable.
    """
    raw_path = ChromeDriverManager().install()
    driver_dir = Path(raw_path).parent

    # The real binary is named 'chromedriver' (no extension)
    real_binary = driver_dir / "chromedriver"
    if real_binary.exists():
        real_binary.chmod(0o755)   # ensure it's executable
        return str(real_binary)

    # Fallback: find any executable file in the same dir
    for f in driver_dir.iterdir():
        if f.is_file() and os.access(f, os.X_OK) and "NOTICE" not in f.name:
            return str(f)

    raise FileNotFoundError(
        f"Could not locate chromedriver binary in {driver_dir}. "
        f"Files present: {list(driver_dir.iterdir())}"
    )


def get_driver(headless: bool = True) -> webdriver.Chrome:
    """
    Build a Selenium Chrome driver configured for Linux headless use.

    Key flags explained:
      --no-sandbox             : Required when running as root or in CI on Linux
      --disable-dev-shm-usage  : Prevents crashes on low /dev/shm (common in containers)
      --disable-blink-features : Hides automation signals from bot-detection scripts
    """
    options = Options()

    if headless:
        options.add_argument("--headless=new")   # "new" headless mode (Chrome 112+)

    # Linux stability flags
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")

    # Reduce bot-detection fingerprint
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )

    service = Service(_get_chromedriver_path())
    driver = webdriver.Chrome(service=service, options=options)

    # Remove the `navigator.webdriver` JS property that sites check
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"}
    )

    driver.implicitly_wait(10)
    return driver
