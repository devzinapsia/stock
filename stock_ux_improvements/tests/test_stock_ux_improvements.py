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
