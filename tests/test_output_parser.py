import unittest

from backend.inference.output_parser import parse_model_output


class OutputParserTests(unittest.TestCase):
    def test_parses_well_formed_response(self):
        parsed = parse_model_output(
            "<schema_link>\nproducts.name, order_items.quantity\n</schema_link>\n"
            "<sql>\nSELECT products.name FROM products\n</sql>"
        )
        self.assertEqual(parsed["schema_link"], "products.name, order_items.quantity")
        self.assertEqual(parsed["sql"], "SELECT products.name FROM products")
        self.assertEqual(parsed["format_error"], "")

    def test_recovers_sql_when_schema_closing_tag_is_missing(self):
        parsed = parse_model_output(
            "<schema_link>\nproducts.name, order_items.quantity\n"
            "SELECT products.name FROM products"
        )
        self.assertEqual(parsed["schema_link"], "products.name, order_items.quantity")
        self.assertEqual(parsed["sql"], "SELECT products.name FROM products")
        self.assertIn("Missing </schema_link>", parsed["format_error"])
        self.assertIn("Missing <sql>", parsed["format_error"])

    def test_extracts_field_references_from_malformed_schema_link(self):
        parsed = parse_model_output(
            "<schema_link>\ncustomers.name, SUM(order_items.quantity) AS total_units\n"
            "FROM customers JOIN order_items ON customers.customer_id = order_items.order_id\n</sql>"
        )
        self.assertEqual(
            parsed["schema_link"],
            "customers.name, order_items.quantity, customers.customer_id, order_items.order_id",
        )
        self.assertEqual(parsed["sql"], "")
        self.assertIn("Malformed schema_link", parsed["format_error"])
        self.assertIn("No SELECT or WITH", parsed["format_error"])


if __name__ == "__main__":
    unittest.main()
