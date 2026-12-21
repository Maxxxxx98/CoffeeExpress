import os
import logging
import sys
import traceback
from datetime import datetime, timezone
from flask import has_request_context
from pathlib import Path
from werkzeug.security import check_password_hash
import json
import re
from functools import wraps
from http import HTTPStatus
from typing import Any, Dict, List, Tuple

from flask import Flask, jsonify, render_template, request, session
from database import get_db_connection, init_db, bind_sql

app = Flask(__name__)

class RequestJsonFormatter(logging.Formatter):
    """Log route templates, never request bodies, headers or query strings."""

    def format(self, record):
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.msg if record.msg in (
                "HTTP request", "Database operation failed"
            ) else "Application event",
        }
        if has_request_context():
            entry.update(
                method=request.method,
                url=request.url_rule.rule if request.url_rule else "<unmatched>",
                client_ip=request.remote_addr,
            )
        if hasattr(record, "status_code"):
            entry["status"] = record.status_code
        if record.exc_info:
            kind, _, tb = record.exc_info
            entry["exception"] = kind.__name__
            # Omit exception values, source text and locals that can contain secrets.
            entry["stack_trace"] = [
                f"{Path(frame.filename).name}:{frame.lineno} in {frame.name}"
                for frame in traceback.extract_tb(tb)
            ]
        return json.dumps(entry, ensure_ascii=False)


def configure_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(RequestJsonFormatter())
    app.logger.handlers = [handler]
    app.logger.propagate = False
    app.logger.setLevel(logging.INFO)


configure_logging()


@app.after_request
def log_response(response):
    app.logger.info("HTTP request", extra={"status_code": response.status_code})
    return response


# Compose supplies the environment. Direct local runs use setup_env.py's hex values.
def setting(key):
    if key in os.environ:
        return os.environ[key]
    path = Path(__file__).with_name(".env")
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name == key:
                return value.strip()
    return None


app.config.update(SECRET_KEY=setting("SECRET_KEY"), ADMIN_HASH_HEX=setting("ADMIN_HASH_HEX"),
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True)

# Permitted state values for the order processing workflow
ALLOWED_STATUSES: Tuple[str, ...] = (
    'Нове',
    'Готується',
    'Готове',
    'Видано',
    'Скасовано'
)

def login_required(handler_func):
    """
    Access control decorator for protected management routes.
    Rejects unauthorized requests with 401 Unauthorized status.
    """
    @wraps(handler_func)
    def wrapper(*args, **kwargs):
        if not session.get('is_admin_authenticated'):
            return jsonify({'error': 'Unauthorized access: admin session required'}), HTTPStatus.UNAUTHORIZED
        return handler_func(*args, **kwargs)
    return wrapper

# --- HTML Template Render Routes ---

@app.route('/')
def home():
    """Render customer-facing storefront page."""
    return render_template('index.html')

@app.route('/admin')
def admin_panel():
    """Render barista and administrative management dashboard."""
    return render_template('admin.html')

# --- Authentication Endpoints ---

@app.route('/api/auth/login', methods=['POST'])
def auth_login():
    """
    Authenticate administrator credentials and initialize secure session.
    Expects: {"username": "...", "password": "..."}
    """
    payload: Dict[str, Any] = request.get_json(silent=True) or {}
    username = str(payload.get('username', '')).strip()
    password = str(payload.get('password', '')).strip()

    encoded = app.config["ADMIN_HASH_HEX"]
    if not encoded or not app.secret_key:
        return jsonify({"error": "Admin login not configured"}), HTTPStatus.SERVICE_UNAVAILABLE
    if username == "admin" and check_password_hash(bytes.fromhex(encoded).decode(), password):
        session['is_admin_authenticated'] = True
        return jsonify({'message': 'Authentication successful'}), HTTPStatus.OK

    return jsonify({'error': 'Invalid administrator credentials'}), HTTPStatus.UNAUTHORIZED

@app.route('/api/auth/logout', methods=['POST'])
def auth_logout():
    """Clear administrator authentication session flag."""
    session.pop('is_admin_authenticated', None)
    return jsonify({'message': 'Session terminated successfully'}), HTTPStatus.OK

@app.route('/api/auth/status', methods=['GET'])
def auth_status():
    """Check current administrative authorization status."""
    return jsonify({'is_authenticated': bool(session.get('is_admin_authenticated'))}), HTTPStatus.OK

# --- RESTful API Services ---

@app.route('/api/products', methods=['GET'])
def fetch_menu():
    """
    Retrieve product items ordered by category and id.
    Returns 200 OK with product records list.
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, name, category, price, description, image_url
                FROM products
                ORDER BY category DESC, id ASC
            ''')
            rows = cursor.fetchall()

        items = [dict(row) for row in rows]
        return jsonify(items), HTTPStatus.OK
    except Exception:
        app.logger.exception("Database operation failed")
        return jsonify({'error': 'Internal server error while loading menu'}), HTTPStatus.INTERNAL_SERVER_ERROR


def is_valid_order_item(item: Any) -> bool:
    """Require a nonblank name and a positive JSON integer, excluding booleans."""
    if not isinstance(item, dict):
        return False
    name = item.get('name')
    quantity = item.get('quantity')
    return (
        isinstance(name, str)
        and bool(name.strip())
        and isinstance(quantity, int)
        and not isinstance(quantity, bool)
        and quantity > 0
    )


@app.route('/api/orders', methods=['POST'])
def submit_order():
    """
    Validate customer contact info, cart structure, and persist new order.
    Returns 201 Created on success or 400 Bad Request on validation failure.
    """
    payload: Dict[str, Any] = request.get_json(silent=True)
    if not payload:
        return jsonify({'error': 'Malformed or empty JSON payload'}), HTTPStatus.BAD_REQUEST

    customer_name = str(payload.get('customer_name', '')).strip()
    customer_phone = str(payload.get('customer_phone', '')).strip()
    pickup_time = str(payload.get('pickup_time', '')).strip()
    items = payload.get('items')
    raw_total = payload.get('total_price')

    # Step 1: Validate customer name
    if not customer_name or len(customer_name) < 2:
        return jsonify({'error': 'Valid customer name is required (min 2 characters)'}), HTTPStatus.BAD_REQUEST

    # Step 2: Validate phone number format (supports 10-13 digits with optional +)
    sanitized_phone = re.sub(r'[\s\-\(\)]', '', customer_phone)
    if not re.match(r'^\+?\d{10,13}$', sanitized_phone):
        return jsonify({'error': 'Invalid contact phone number format'}), HTTPStatus.BAD_REQUEST

    # Step 3: Validate pickup time availability
    if not pickup_time:
        return jsonify({'error': 'Pickup time preference must be specified'}), HTTPStatus.BAD_REQUEST

    # Step 4: Validate items list and item payload integrity
    if not isinstance(items, list) or len(items) == 0:
        return jsonify({'error': 'Cart cannot be empty; minimum one item required'}), HTTPStatus.BAD_REQUEST

    if not all(is_valid_order_item(entry) for entry in items):
        return jsonify({'error': 'Invalid item structure in order items list'}), HTTPStatus.BAD_REQUEST

    # Step 5: Validate total order sum
    try:
        total_amount = round(float(raw_total), 2)
        if total_amount <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        return jsonify({'error': 'Total order sum must be a positive numeric value'}), HTTPStatus.BAD_REQUEST

    # Serialize items list to JSON string for SQLite storage
    serialized_items = json.dumps(items, ensure_ascii=False)

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(bind_sql('''
                INSERT INTO orders (customer_name, customer_phone, items_json, total_price, pickup_time, status)
                VALUES (?, ?, ?, ?, ?, 'Нове')
                RETURNING id
            '''), (customer_name, customer_phone, serialized_items, total_amount, pickup_time))
            generated_id = cursor.fetchone()['id']
            conn.commit()

        return jsonify({
            'message': 'Order registered successfully',
            'order_id': generated_id,
            'status': 'Нове'
        }), HTTPStatus.CREATED
    except Exception:
        app.logger.exception("Database operation failed")
        return jsonify({'error': 'Database operation failure'}), HTTPStatus.INTERNAL_SERVER_ERROR

@app.route('/api/orders', methods=['GET'])
@login_required
def list_orders():
    """
    Retrieve all customer orders for administrative inspection.
    Requires active admin session. Returns 200 OK.
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, customer_name, customer_phone, items_json, total_price, pickup_time, status, CAST(created_at AS TEXT) AS created_at
                FROM orders
                ORDER BY id DESC
            ''')
            records = cursor.fetchall()

        order_list: List[Dict[str, Any]] = []
        for record in records:
            entity = dict(record)
            try:
                entity['items'] = json.loads(entity['items_json'])
            except Exception:
                entity['items'] = []
            order_list.append(entity)

        return jsonify(order_list), HTTPStatus.OK
    except Exception:
        app.logger.exception("Database operation failed")
        return jsonify({'error': 'Failed to query orders log'}), HTTPStatus.INTERNAL_SERVER_ERROR

@app.route('/api/orders/<int:order_id>/status', methods=['PATCH'])
@login_required
def modify_order_status(order_id: int):
    """
    Transition the workflow state of an existing order.
    Requires active admin session. Returns 200 OK or 400/404 on invalid input.
    """
    payload: Dict[str, Any] = request.get_json(silent=True) or {}
    new_status = str(payload.get('status', '')).strip()

    if new_status not in ALLOWED_STATUSES:
        return jsonify({
            'error': f'Invalid status transition. Allowed values: {", ".join(ALLOWED_STATUSES)}'
        }), HTTPStatus.BAD_REQUEST

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(bind_sql('UPDATE orders SET status = ? WHERE id = ?'), (new_status, order_id))
            affected = cursor.rowcount
            conn.commit()

        if affected == 0:
            return jsonify({'error': f'Order with id {order_id} does not exist'}), HTTPStatus.NOT_FOUND

        return jsonify({
            'message': 'Status successfully updated',
            'order_id': order_id,
            'new_status': new_status
        }), HTTPStatus.OK
    except Exception:
        app.logger.exception("Database operation failed")
        return jsonify({'error': 'Database update failure'}), HTTPStatus.INTERNAL_SERVER_ERROR

if __name__ == '__main__':
    # Initialize database tables on server startup if not present
    init_db()
    app.run(host='127.0.0.1', port=5000, debug=False)
