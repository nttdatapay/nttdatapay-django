import json
import uuid
from time import gmtime, strftime
from urllib.parse import quote

import requests
from django.conf import settings
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import oauth_util
from .atom_aes import AtomAES

atomenc = AtomAES()


def _get(d, *keys, default="N/A"):
    current = d
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current if current not in (None, "") else default


def build_order_payload(amount):
    """Build the ORDER_API payInstrument payload for the given amount."""
    merch_txn_id = uuid.uuid4().hex[:12]
    txn_date = strftime("%Y-%m-%d %H:%M:%S", gmtime())

    return {
        "payInstrument": {
            "headDetails": {"version": "OTSv1.1", "api": "ORDER_API", "platform": "FLASH"},
            "merchDetails": {
                "merchId": settings.OTS_MERCH_ID,
                "merchTxnId": merch_txn_id,
                "merchTxnDate": txn_date,
            },
            "payDetails": {
                "amount": amount,
                "product": settings.OTS_PRODUCT,
                "custAccNo": settings.OTS_CUSTOMER_ACCOUNT_NO,
                "txnCurrency": "INR",
                "prodDetails": [
                    {"prodName": settings.OTS_PRODUCT, "prodAmount": amount}
                ],
            },
            "custDetails": {
                "custEmail": settings.OTS_CUSTOMER_EMAIL,
                "custMobile": settings.OTS_CUSTOMER_MOBILE,
            },
            "extras": {"udf1": "", "udf2": "", "udf3": "", "udf4": "", "udf5": ""},
        }
    }


def request_order_id(amount):
    """
    Run the OAuth + Order API flow for the given amount.

    Returns (order_id, request_payload) where request_payload is the plain
    (unencrypted) payInstrument dict that was sent, for display purposes.
    Raises RuntimeError on any failure.
    """
    # Step 1: OAuth - exchange merchId/clientSecret for an access token
    oauth_result = oauth_util.get_access_token(
        settings.OTS_OAUTH_URL, settings.OTS_MERCH_ID, settings.OTS_CLIENT_SECRET
    )
    if not oauth_result.get("success"):
        raise RuntimeError(f"Failed to obtain access token: {oauth_result.get('error')}")

    access_token = oauth_result["access_token"]

    # Step 2: build + encrypt the Order API payload
    payment_data = build_order_payload(amount)
    encData = atomenc.encrypt(json.dumps(payment_data), settings.OTS_REQUEST_ENCRYPTION_KEY)

    post_data = f"encData={quote(encData, safe='')}&merchId={settings.OTS_MERCH_ID}"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    res = requests.post(settings.OTS_ORDER_URL, data=post_data.encode("utf-8"), headers=headers, timeout=30)

    if res.status_code != 200:
        raise RuntimeError(f"Order API HTTP Error: {res.status_code}\n{res.text}")

    response_text = res.text

    if "merchId=" in response_text and "encData=" in response_text:
        # URL-encoded response: encData=...&merchId=...
        parsed = dict(
            part.split("=", 1) for part in response_text.split("&") if "=" in part
        )
        enc_resp = parsed.get("encData", "")
        decrypted = atomenc.decrypt(enc_resp, settings.OTS_RESPONSE_ENCRYPTION_KEY)
        response_data = json.loads(decrypted)
    else:
        # Plain JSON response
        response_data = json.loads(response_text)

    order_id = response_data.get("orderId")
    if not order_id and response_data.get("responseDetails", {}).get("txnStatusCode") == "OTS0000":
        order_id = response_data.get("atomTokenId", "")

    if not order_id:
        error_msg = response_data.get("responseDetails", {}).get("message", "Transaction failed")
        raise RuntimeError(error_msg)

    return order_id, payment_data


@require_GET
def landing(request):
    """
    On page load (GET /): run the OAuth + Order API flow for the default
    amount, then render the order id, amount and merchant id with a Pay Now
    button that opens the AtomPaynetz checkout directly (no further backend
    call), plus a Show JSON Request toggle for the payload that was sent.
    """
    try:
        order_id, request_payload = request_order_id(settings.OTS_DEFAULT_AMOUNT)
    except Exception as e:
        return render(request, "payments/error.html", {"error": str(e)}, status=502)

    return render(request, "payments/landing.html", {
        "cdn_link": settings.OTS_NDPSI_JS_CDN_LINK,
        "order_id": order_id,
        "merch_id": settings.OTS_MERCH_ID,
        "amount": settings.OTS_DEFAULT_AMOUNT,
        "cust_email": settings.OTS_CUSTOMER_EMAIL,
        "cust_mobile": settings.OTS_CUSTOMER_MOBILE,
        "return_url": settings.OTS_RETURN_URL,
        "request_json": json.dumps(request_payload, indent=2),
    })


@csrf_exempt
@require_POST
def handle_response(request):
    """Gateway callback (POST /response/): decrypt and render the result page."""
    try:
        encData = request.POST.get("encData", "")

        # AES-256-GCM decryption (no salt / PBKDF2)
        decrypted = atomenc.decrypt(encData, settings.OTS_RESPONSE_ENCRYPTION_KEY)
        decoded = json.loads(decrypted)

        instrument = decoded.get("payInstrument", {})

        merchTxnId = _get(instrument, "merchDetails", "merchTxnId")
        atomTxnId = _get(instrument, "payDetails", "atomTxnId")
        statusCode = _get(instrument, "responseDetails", "statusCode")
        description = _get(instrument, "responseDetails", "description")

        if statusCode == "OTS0000":
            title, badge_class = "Successful", "badge-success"
        elif statusCode == "OTS0551":
            title, badge_class = "Pending", "badge-pending"
        else:
            title, badge_class = "Failed", "badge-failed"

        return render(request, "payments/response.html", {
            "title": title,
            "badge_class": badge_class,
            "merchTxnId": merchTxnId,
            "atomTxnId": atomTxnId,
            "statusCode": statusCode,
            "description": description,
            "full_json": json.dumps(decoded, indent=2),
        })

    except Exception as e:
        return render(request, "payments/error.html", {"error": str(e)}, status=500)
