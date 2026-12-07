import json
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from django.conf import settings


class SSLCommerzError(Exception):
    pass


class SSLCommerzUnavailable(SSLCommerzError):
    pass


class SSLCommerzValidationError(SSLCommerzError):
    pass


def _gateway_base_url():
    if settings.SSLCOMMERZ_IS_SANDBOX:
        return 'https://sandbox.sslcommerz.com'
    return 'https://securepay.sslcommerz.com'


def _api_request(url, data):
    request = Request(
        url,
        data=urlencode(data).encode('utf-8'),
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST',
    )
    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SSLCommerzUnavailable('Could not communicate with the payment gateway.') from exc
    if not isinstance(result, dict):
        raise SSLCommerzError('The payment gateway returned an invalid response.')
    return result


def _credentials():
    store_id = settings.SSLCOMMERZ_STORE_ID
    store_password = settings.SSLCOMMERZ_STORE_PASSWORD
    if not store_id or not store_password:
        raise SSLCommerzError(
            'SSLCommerz is not configured. Add the store ID and store password to the server environment.'
        )
    return store_id, store_password


def configuration_problems():
    """Return human-readable reasons why SSLCommerz checkout cannot start yet (empty list means ready)."""
    problems = []
    if not settings.SSLCOMMERZ_STORE_ID or not settings.SSLCOMMERZ_STORE_PASSWORD:
        problems.append(
            'Payments are not set up yet. Add SSLCOMMERZ_STORE_ID and SSLCOMMERZ_STORE_PASSWORD '
            'to your .env file (or server environment) and restart the server.'
        )
    callback_base = settings.PAYMENT_CALLBACK_BASE_URL
    if not callback_base:
        problems.append(
            'PAYMENT_CALLBACK_BASE_URL is not set. SSLCommerz needs a public address to return '
            'customers to after payment, so the payment page cannot show payment options without it.'
        )
    elif urlsplit(callback_base).scheme != 'https':
        problems.append(
            'PAYMENT_CALLBACK_BASE_URL must start with https://. SSLCommerz rejects http and localhost '
            'callback addresses, which is why no payment options appear. Use a public HTTPS tunnel or your domain.'
        )
    return problems


def create_payment_session(*, billing_transaction, details, callback_urls):
    store_id, store_password = _credentials()
    payload = {
        'store_id': store_id,
        'store_passwd': store_password,
        'total_amount': f'{billing_transaction.amount_bdt:.2f}',
        'currency': 'BDT',
        'tran_id': billing_transaction.merchant_transaction_id,
        'product_category': 'research subscription',
        'product_name': billing_transaction.plan.name,
        'product_profile': 'general',
        'success_url': callback_urls['success'],
        'fail_url': callback_urls['fail'],
        'cancel_url': callback_urls['cancel'],
        'ipn_url': callback_urls['ipn'],
        'cus_name': details['full_name'],
        'cus_email': details['email'],
        'cus_phone': details['phone'],
        'cus_add1': details['address'],
        'cus_city': details['city'],
        'cus_postcode': details['postcode'],
        'cus_country': 'Bangladesh',
        'shipping_method': 'NO',
        'num_of_item': '1',
    }
    result = _api_request(f'{_gateway_base_url()}/gwprocess/v4/api.php', payload)
    if result.get('status') != 'SUCCESS':
        raise SSLCommerzError('SSLCommerz could not start the payment session.')

    payment_url = result.get('GatewayPageURL', '')
    parsed_url = urlsplit(payment_url)
    expected_host = urlsplit(_gateway_base_url()).hostname
    if parsed_url.scheme != 'https' or parsed_url.hostname != expected_host:
        raise SSLCommerzError('SSLCommerz returned an unexpected payment URL.')
    return result


def validate_payment(*, validation_id, merchant_transaction_id, expected_amount):
    store_id, store_password = _credentials()
    result = _api_request(
        f'{_gateway_base_url()}/validator/api/validationserverAPI.php',
        {
            'val_id': validation_id,
            'store_id': store_id,
            'store_passwd': store_password,
            'format': 'json',
        },
    )

    if result.get('status') not in {'VALID', 'VALIDATED'}:
        raise SSLCommerzValidationError('The payment gateway did not validate this transaction.')
    if result.get('tran_id') != merchant_transaction_id:
        raise SSLCommerzValidationError('The validated payment does not match this order.')
    if result.get('currency') != 'BDT':
        raise SSLCommerzValidationError('The validated payment currency does not match this order.')
    try:
        actual_amount = Decimal(str(result.get('amount', '')))
    except InvalidOperation as exc:
        raise SSLCommerzValidationError('The gateway returned an invalid payment amount.') from exc
    if actual_amount != expected_amount:
        raise SSLCommerzValidationError('The validated payment amount does not match this order.')
    if str(result.get('risk_level', '0')) == '1':
        raise SSLCommerzValidationError('This payment was flagged for manual review and was not activated.')
    return result
