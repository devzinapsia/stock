from odoo.exceptions import AccessError
from odoo.tests import new_test_user
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger


class TestZinapsiaProductBrand(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.brand = cls.env["zinapsia.product.brand"].create({"name": "Acme"})

    def test_create_brand_and_assign_to_product(self):
        product = self.env["product.template"].create(
            {
                "name": "Test Product With Brand",
                "zinapsia_brand_id": self.brand.id,
                "zinapsia_model": "X-100",
            }
        )
        self.assertEqual(product.zinapsia_brand_id, self.brand)
        self.assertEqual(product.zinapsia_model, "X-100")

    def test_product_without_brand_or_model(self):
        product = self.env["product.template"].create({"name": "Test Product Without Brand"})
        self.assertFalse(product.zinapsia_brand_id)
        self.assertFalse(product.zinapsia_model)

    def test_search_products_by_brand(self):
        product = self.env["product.template"].create(
            {"name": "Searchable Product", "zinapsia_brand_id": self.brand.id}
        )
        found = self.env["product.template"].search([("zinapsia_brand_id", "=", self.brand.id)])
        self.assertIn(product, found)

    def test_group_products_by_brand(self):
        self.env["product.template"].create(
            {"name": "Grouped Product 1", "zinapsia_brand_id": self.brand.id}
        )
        self.env["product.template"].create(
            {"name": "Grouped Product 2", "zinapsia_brand_id": self.brand.id}
        )
        groups = self.env["product.template"]._read_group(
            [("zinapsia_brand_id", "=", self.brand.id)],
            groupby=["zinapsia_brand_id"],
            aggregates=["__count"],
        )
        self.assertTrue(groups)
        brand, count = groups[0]
        self.assertEqual(brand, self.brand)
        self.assertGreaterEqual(count, 2)

    def test_brand_name_uniqueness(self):
        with mute_logger("odoo.sql_db"), self.assertRaises(Exception):
            with self.env.cr.savepoint():
                self.env["zinapsia.product.brand"].create({"name": "Acme"})

    def test_brand_chatter(self):
        self.assertIsInstance(self.brand, self.env.registry["mail.thread"])
        self.assertTrue(hasattr(self.brand, "message_ids"))
        self.brand.message_post(body="Test message")
        self.assertTrue(self.brand.message_ids)

    def test_views_load(self):
        for model, views in (
            ("zinapsia.product.brand", ("list", "form", "search")),
            ("product.template", ("list", "form", "search", "kanban")),
        ):
            for view_type in views:
                with self.subTest(model=model, view_type=view_type):
                    view = self.env[model].get_view(view_type=view_type)
                    if model == "product.template" and view_type != "search":
                        self.assertIn("zinapsia_model", view["arch"])

    def test_access_rights(self):
        stock_user = new_test_user(self.env, login="brand_user", groups="stock.group_stock_user")
        manager = new_test_user(self.env, login="brand_manager", groups="stock.group_stock_manager")
        plain_user = new_test_user(self.env, login="brand_plain", groups="base.group_user")

        self.assertEqual(self.brand.with_user(stock_user).name, "Acme")
        with self.assertRaises(AccessError):
            self.brand.with_user(stock_user).write({"name": "Changed"})
        self.brand.with_user(manager).write({"name": "Changed"})
        self.env["zinapsia.product.brand"].with_user(manager).create({"name": "New"}).unlink()
        self.assertFalse(self.brand.with_user(plain_user).has_access("read"))
