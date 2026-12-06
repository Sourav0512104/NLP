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
"""


def create_sample_database(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    with sqlite3.connect(path) as connection:
        connection.executescript(SCHEMA)
    return path
