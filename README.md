# Bib Autobuy

Watches an onreg bib-exchange page and opens checkout as soon as a resale entry becomes available. You finish payment in Chrome.

Use it with events that offer an Onreg bib exchange. Copenhagen Marathon discontinued its resale platform starting with the 2027 race. [Organizer announcement](https://copenhagenmarathon.dk/en/entries-for-copenhagen-marathon-2027-will-be-allocated-through-a-lottery/)

## Quick start

```bash
# 1. Clone the repo
git clone https://github.com/<your-user>/bib-autobuy.git
cd bib-autobuy

# 2. Create a virtual environment & install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Open the desktop window
python autobuy_ui.py
```

On macOS you can double-click **Bib Autobuy.command** in Finder after installing the dependencies. The launcher uses the project's `.venv` when present. The desktop window uses Tkinter, which is included with most desktop Python installations.

Enter an **event ID** or paste the **onreg bib-exchange link**, then choose **Start watching**. Choose **Stop watching** to end the watch. When a bib becomes available, finish payment in Chrome, then close Chrome from the desktop window or from Chrome itself.

If you already have a `config.yaml`, the window fills in its event and uses its watcher settings. Chrome stays visible for checkout.

## Command-line use

```bash
# Copy the example config and set your event URL
cp config.example.yaml config.yaml
# edit config.yaml with your event details

# Run the CLI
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
| `bring_to_foreground` | `true` | Bring Chrome to front after click |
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
