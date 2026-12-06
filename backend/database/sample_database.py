from contextlib import closing
import sqlite3
from pathlib import Path


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    signup_date TEXT NOT NULL
);

CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL
);

CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    order_date TEXT NOT NULL,
    status TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL,
    amount REAL NOT NULL,
    method TEXT NOT NULL,
    paid_date TEXT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id)
);

CREATE TABLE warehouses (
    warehouse_id INTEGER PRIMARY KEY,
    location TEXT NOT NULL,
    capacity INTEGER NOT NULL
);

CREATE TABLE inventory (
    inventory_id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL,
    warehouse_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(product_id),
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(warehouse_id)
);

-- Realistic distractor tables for T1 (5 distractors) and T2 (15 distractors) RAG noise testing
CREATE TABLE suppliers (
    supplier_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    rating REAL NOT NULL
);

CREATE TABLE shipments (
    shipment_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL,
    carrier TEXT NOT NULL,
    shipped_date TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE returns (
    return_id INTEGER PRIMARY KEY,
    order_item_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    refund_amount REAL NOT NULL,
    return_date TEXT NOT NULL
);

CREATE TABLE discounts (
    discount_id INTEGER PRIMARY KEY,
    code TEXT NOT NULL,
    category TEXT NOT NULL,
    percent_off REAL NOT NULL
);

CREATE TABLE product_reviews (
    review_id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL,
    customer_id INTEGER NOT NULL,
    rating INTEGER NOT NULL,
    created_date TEXT NOT NULL
);

CREATE TABLE support_tickets (
    ticket_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    subject TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE employees (
    employee_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    department_id INTEGER NOT NULL,
    role TEXT NOT NULL
);

CREATE TABLE departments (
    department_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    budget REAL NOT NULL
);

CREATE TABLE marketing_campaigns (
    campaign_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    channel TEXT NOT NULL,
    spend REAL NOT NULL
);

CREATE TABLE invoices (
    invoice_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL,
    total_due REAL NOT NULL,
    issued_date TEXT NOT NULL
);

CREATE TABLE wishlists (
    wishlist_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    added_date TEXT NOT NULL
);

CREATE TABLE audit_logs (
    log_id INTEGER PRIMARY KEY,
    entity_type TEXT NOT NULL,
    action TEXT NOT NULL,
    created_at TEXT NOT NULL
);

INSERT INTO customers VALUES
(1, 'Asha Rao', 'India', '2024-01-10'),
(2, 'Mateo Silva', 'Brazil', '2024-02-14'),
(3, 'Emma Chen', 'USA', '2024-03-05'),
(4, 'Noah Smith', 'United States', '2024-04-20'),
(5, 'Priya Nair', 'India', '2024-06-01');

INSERT INTO products VALUES
(1, 'Mechanical Keyboard', 'Peripherals', 89.99),
(2, 'USB-C Cable', 'Accessories', 12.50),
(3, '27-inch Monitor', 'Displays', 299.00),
(4, 'Laptop Stand', 'Accessories', 49.99),
(5, 'Noise Cancelling Headphones', 'Audio', 199.99);

INSERT INTO orders VALUES
(101, 1, '2024-07-01', 'paid'),
(102, 2, '2024-07-03', 'paid'),
(103, 3, '2024-07-08', 'shipped'),
(104, 4, '2024-07-10', 'paid'),
(105, 5, '2024-08-02', 'cancelled');

INSERT INTO order_items VALUES
(1, 101, 1, 1),
(2, 101, 2, 2),
(3, 102, 3, 1),
(4, 103, 5, 1),
(5, 104, 4, 2),
(6, 105, 2, 3);

INSERT INTO payments VALUES
(1, 101, 114.99, 'card', '2024-07-01'),
(2, 102, 299.00, 'bank', '2024-07-03'),
(3, 103, 199.99, 'card', '2024-07-08'),
(4, 104, 99.98, 'paypal', '2024-07-10');

INSERT INTO warehouses VALUES
(1, 'Mumbai', 5000),
(2, 'Sao Paulo', 3500),
(3, 'Seattle', 8000);

INSERT INTO inventory VALUES
(1, 1, 1, 40),
(2, 2, 1, 200),
(3, 3, 2, 25),
(4, 4, 3, 80),
(5, 5, 3, 30);

INSERT INTO suppliers VALUES
(1, 'KeyTech Supply', 'India', 4.8),
(2, 'Global Optics', 'USA', 4.5);

INSERT INTO shipments VALUES
(1, 101, 'BlueDart', '2024-07-02', 'delivered'),
(2, 103, 'FedEx', '2024-07-09', 'in_transit');

INSERT INTO returns VALUES
(1, 6, 'Cancelled before dispatch', 37.50, '2024-08-03');

INSERT INTO discounts VALUES
(1, 'AUDIO10', 'Audio', 10.0),
(2, 'WELCOME5', 'Accessories', 5.0);

INSERT INTO product_reviews VALUES
(1, 1, 1, 5, '2024-07-05'),
(2, 3, 2, 4, '2024-07-11');

INSERT INTO support_tickets VALUES
(1, 5, 'Order cancellation', 'normal', 'closed');

INSERT INTO employees VALUES
(1, 'Kiran Verma', 1, 'Operations Lead');

INSERT INTO departments VALUES
(1, 'Fulfillment', 120000.0);

INSERT INTO marketing_campaigns VALUES
(1, 'Summer Tech', 'Search', 4500.0);

INSERT INTO invoices VALUES
(1, 101, 114.99, '2024-07-01');

INSERT INTO wishlists VALUES
(1, 1, 5, '2024-07-15');

INSERT INTO audit_logs VALUES
(1, 'order', 'created', '2024-07-01');
"""


def create_sample_database(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            connection.executescript(SCHEMA)
    return path
