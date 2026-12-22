from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockUxImprovements(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "Test vendor"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Test storable product",
                "is_storable": True,
                "purchase_method": "purchase",
            }
        )

    def _confirm_and_receive_po(self, qty):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    Command.create({"product_id": self.product.id, "product_qty": qty, "price_unit": 10.0})
                ],
            }
        )
        order.button_confirm()
        self._validate(order.picking_ids)
        return order

    def _validate(self, picking):
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")

    def _return(self, picking, qty):
        return_picking = self.env["stock.picking"].browse(picking.action_return()["res_id"])
        return_picking.move_ids.product_uom_qty = qty
        self._validate(return_picking)
        self.assertTrue(return_picking.move_ids.to_refund)
        return return_picking

    def _exchange(self, order, qty):
        return_picking = self._return(order.picking_ids, qty)
        return self.env["stock.picking"].browse(return_picking.action_exchange()["res_id"])

    def test_exchanged_return_not_counted_as_returned(self):
        order = self._confirm_and_receive_po(2)
        line = order.order_line
        self.assertEqual(line.qty_to_invoice, 2)

        exchange_picking = self._exchange(order, 1)

        self.assertEqual(line.qty_returned, 0)
        self.assertEqual(line.qty_received, 1)
        self.assertEqual(line.qty_to_invoice, 2, "An exchange must not reduce what is still to bill")
        self.assertEqual(line.receipt_status, "partial", "The replacement is still pending")

        self._validate(exchange_picking)

        self.assertEqual(line.qty_returned, 0)
        self.assertEqual(line.qty_received, 2)
        self.assertEqual(line.qty_to_invoice, 2)
        self.assertEqual(line.receipt_status, "full")

    def test_return_counts_again_when_exchange_cancelled(self):
        order = self._confirm_and_receive_po(2)
        line = order.order_line

        self._exchange(order, 1).action_cancel()

        self.assertEqual(line.qty_returned, 1)
        self.assertEqual(line.receipt_status, "full")

    def test_plain_return_still_counted(self):
        order = self._confirm_and_receive_po(2)
        line = order.order_line

        self._return(order.picking_ids, 1)

        self.assertEqual(line.qty_returned, 1)
        self.assertEqual(line.receipt_status, "full")

    def test_cancel_remaining_after_exchange_keeps_ordered_quantity(self):
        order = self._confirm_and_receive_po(2)
        line = order.order_line
        self._validate(self._exchange(order, 1))

        line.button_cancel_remaining()

        self.assertEqual(line.product_qty, 2)

    def test_exchange_of_replaced_product(self):
        """The return of a product that is no longer in the line is ignored."""
        order = self._confirm_and_receive_po(2)
        line = order.order_line
        self._exchange(order, 1)

        line.product_id = self.product.copy()
        line.invalidate_recordset()

        self.assertEqual(line.qty_returned, 0)

    def _receive_partially(self, picking, qty):
        picking.action_assign()
        picking.move_ids.quantity = qty
        picking.move_ids.picked = True
        action = picking.button_validate()
        if isinstance(action, dict):
            self.env[action["res_model"]].with_context(**action["context"]).create({}).process()
        self.assertEqual(picking.state, "done")

    def _order_with_exchange(self, ordered, received, exchanged, purchase_method="purchase"):
        """Order, receive (leaving a backorder), return for an exchange."""
        self.product.purchase_method = purchase_method
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [(0, 0, {"product_id": self.product.id, "product_qty": ordered, "price_unit": 10.0})],
            }
        )
        order.button_confirm()
        receipt = order.picking_ids
        if received < ordered:
            self._receive_partially(receipt, received)
        else:
            self._validate(receipt)
        return_picking = self._return(receipt, exchanged)
        exchange_picking = self.env["stock.picking"].browse(return_picking.action_exchange()["res_id"])
        return order.order_line, exchange_picking

    def test_cancel_remaining_with_pending_exchange(self):
        for ordered in (2, 3):
            for purchase_method in ("purchase", "receive"):
                with self.subTest(ordered=ordered, purchase_method=purchase_method):
                    line, exchange_picking = self._order_with_exchange(ordered, 2, 1, purchase_method)

                    line.button_cancel_remaining()

                    self.assertEqual(line.product_qty, 2, "Only what will not arrive is cancelled")
                    self.assertEqual(line.qty_returned, 0)
                    self.assertEqual(line.receipt_status, "partial", "The replacement is still pending")
                    self.assertFalse(line.order_id.with_returns)
                    self.assertNotEqual(exchange_picking.state, "cancel")

                    self._validate(exchange_picking)

                    self.assertEqual(line.qty_received, 2)
                    self.assertEqual(line.qty_to_invoice, 2, "Both units can be billed")
                    self.assertEqual(line.receipt_status, "full")

    def test_cancel_remaining_with_partly_received_exchange(self):
        line, exchange_picking = self._order_with_exchange(4, 3, 2)
        self._receive_partially(exchange_picking, 1)

        line.button_cancel_remaining()

        self.assertEqual(line.product_qty, 3)
        self._validate(exchange_picking.backorder_ids)
        self.assertEqual(line.qty_received, 3)
        self.assertEqual(line.qty_to_invoice, 3)

    def test_cancel_remaining_with_exchange_and_plain_return(self):
        line, exchange_picking = self._order_with_exchange(4, 3, 1)
        receipt = exchange_picking.return_id.return_id
        self._return(receipt, 1)

        line.button_cancel_remaining()

        self.assertEqual(line.product_qty, 3, "1 kept, 1 returned and 1 to be replaced")
        self.assertEqual(line.qty_returned, 1)
        self.assertNotEqual(exchange_picking.state, "cancel")

    def test_cancel_remaining_without_exchange(self):
        line, exchange_picking = self._order_with_exchange(3, 2, 1)
        exchange_picking.action_cancel()

        line.button_cancel_remaining()

        self.assertEqual(line.product_qty, 2)
        self.assertEqual(line.qty_returned, 1)
