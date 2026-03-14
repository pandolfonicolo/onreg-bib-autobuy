# Bib Autobuy

Automatically monitors an [onreg.com](https://www.onreg.com/) bib-exchange page and purchases a resale entry as soon as one becomes available.

Built for races like the Copenhagen Marathon, but works with **any event** on the same platform — just change the URL or event ID.

## Quick start

```bash
# 1. Clone the repo
git clone https://github.com/<your-user>/bib-autobuy.git
cd bib-autobuy

# 2. Create a virtual environment & install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Copy the example config and set your event URL
cp config.example.yaml config.yaml
# edit config.yaml with your event details

# 4. Run
python autobuy.py
```

## Configuration

All settings live in `config.yaml` (git-ignored so your personal URL stays private).  
You can also override any setting via CLI flags:

```bash
# Full URL
python autobuy.py --url "https://secure.onreg.com/onreg2/bibexchange/?eventid=7143&language=us"

# Or just the event ID
python autobuy.py --event-id 7143

# Other flags
python autobuy.py --reload-delay 0.5 --max-attempts 10 --headless
```

| Setting | Default | Description |
|---|---|---|
| `url` | *(none)* | Full bib-exchange URL |
| `event_id` | *(none)* | onreg event ID (URL is built automatically) |
| `language` | `us` | Language code appended to the URL |
| `button_class` | *(auto)* | CSS class of the Buy button; auto-detected if empty |
| `no_listing_text` | `There are currently no race numbers for sale` | Text shown when nothing is available |
| `max_attempts` | `5` | Browser restarts before giving up |
| `reload_delay` | `0.2` | Seconds between page reloads |
| `wait_for_button` | `5` | Max seconds to wait for the button |
| `bring_to_foreground` | `true` | Bring Chrome to front after click (macOS) |
| `headless` | `false` | Run without a visible browser window |

## How it works

1. Opens Chrome via Selenium and navigates to the bib-exchange page.
2. Continuously reloads the page looking for a **Buy** button.
3. When a listing appears, clicks Buy, accepts any confirmation alert/dialog.
4. Leaves the browser open so you can complete payment manually.

## Requirements

- Python 3.10+
- Google Chrome installed
- ChromeDriver is installed automatically by `webdriver-manager`

## License

MIT
