# NTTDATA Payment Services India Payment Integration (Django) - v2

Django implementation of the OTS v2 flow: OAuth 2.0 + Order API, AES-256-GCM
encryption (no salt/PBKDF2). 

## Setup

### 1. Install dependencies

```bash
pip install django pycryptodome requests
```

### 2. Configuration

Copy `env.sample` to `.env` in this folder (next to `manage.py`) and fill in
real UAT/production values (merchant ID, OAuth client secret, AES-GCM keys
from the Merchant Console, customer test details, endpoint URLs).
**Never commit `.env`.** All of these are required - there are no hardcoded
fallbacks in `nttdjango/settings.py`; the app raises `ImproperlyConfigured`
at startup if any are missing.

### 3. Run

```bash
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Open `http://127.0.0.1:8000/`.

## Flow

1. `GET /` -> `payments/views.landing` calls `request_order_id()` immediately on page load:
   - `oauth_util.get_access_token()` -> OAuth token endpoint (Basic auth) -> `access_token`.
   - Builds the `ORDER_API` payInstrument payload, encrypts it with `atom_aes.AtomAES.encrypt()` (AES-256-GCM, `OTS_REQUEST_ENCRYPTION_KEY`).
   - POSTs to the Order API with `Authorization: Bearer <access_token>`.
   - Decrypts the response (`OTS_RESPONSE_ENCRYPTION_KEY`), extracts `orderId`.
2. `payments/templates/payments/landing.html` renders the page with the `orderId`, merchant id and amount, a **Pay Now** button, and a **Show JSON Request** toggle for the payload that was sent.
3. Click **Pay Now** -> the browser calls `new AtomPaynetz({atomTokenId: orderId, merchId, custEmail, custMobile, returnUrl}, "uat")` directly (no further backend call) to open the hosted checkout (iframe).
4. Gateway posts the result to `/response/` -> `payments/views.handle_response` decrypts (AES-256-GCM) and renders the outcome (status badge, Merchant Txn ID, Atom Txn ID, Status Code, Description, plus a show/hide toggle for the full decrypted JSON).

## Known gotcha: checkout popup gets stuck, never returns to the iframe

**Symptom:** the UAT simulator opens a popup window from inside the checkout
iframe, and that popup never redirects back - the flow hangs.

**Cause:** Django's `SecurityMiddleware` sends a `Cross-Origin-Opener-Policy`
header, defaulting to `same-origin` since Django 4.0. That isolates the
iframe's browsing context from the simulator's popup, so the popup loses its
`window.opener` reference and can't hand control back into the main
AtomPaynetz flow.

**Fix:** `nttdjango/settings.py` sets:

```python
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin-allow-popups'
```

This is carried over from the old `../ntt-django/ntt-django-master` kit
(`NTTDATAPAY_Django/settings.py`), which already had it. **If this line is
ever removed (e.g. during a settings reset or a fresh `startproject`), the
popup-stuck issue will come back.**

## Files

- `payments/views.py` - `landing` (`/`, runs OAuth + Order API on load), `handle_response` (`/response/`)
- `payments/urls.py` - app routes, included from `nttdjango/urls.py`
- `payments/atom_aes.py` - AES-256-GCM encrypt/decrypt
- `payments/oauth_util.py` - OAuth 2.0 access-token retrieval
- `payments/templates/payments/landing.html` - amount + Pay Now page
- `payments/templates/payments/response.html` - result page with show/hide full JSON
- `payments/templates/payments/error.html` - decrypt/parse error page
- `nttdjango/settings.py` - loads `.env`, exposes `OTS_*` settings, sets the COOP header above
- `env.sample` - template for `.env`
