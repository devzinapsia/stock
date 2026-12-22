##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import api, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    @api.depends("move_ids.picking_id.return_ids.state")
    @api.depends_context("stock_ux_cancel_remaining")
    def _compute_qty_returned(self):
        # purchase_stock_ux counts every done vendor return marked "to_refund"
        # as returned, and subtracts that from qty_to_invoice on lines billed
        # on ordered quantities. A return made with "Create exchanges" is
        # followed by the replacement receipt (a return of that return), so
        # the vendor never owes a refund for it: counting it left the order
        # waiting for a negative bill forever, and "Create Bill" would issue
        # a credit note nobody asked for. Returns that have a live (not
        # cancelled) return of their own are therefore not counted; if the
        # replacement is cancelled, the return counts again.
        super()._compute_qty_returned()
        for line in self:
            exchanged_moves = line.move_ids.filtered(
                lambda move: move.state == "done"
                and move.to_refund
                and move._is_purchase_return()
                and move.picking_id.return_ids.filtered(lambda picking: picking.state != "cancel")
            )
            line.qty_returned -= sum(
                move.product_uom._compute_quantity(move.product_uom_qty, line.product_uom_id)
                for move in exchanged_moves
            )
            if self.env.context.get("stock_ux_cancel_remaining"):
                line.qty_returned += line._get_exchange_qty_to_keep(exchanged_moves)

    def button_cancel_remaining(self):
        """purchase_stock_ux lowers the ordered quantity to received + returned.
        Units out for an exchange are in neither, so they were lost and could
        not be billed: count them while the button works."""
        lines = self.with_context(stock_ux_cancel_remaining=True)
        res = super(PurchaseOrderLine, lines).button_cancel_remaining()
        # the stored fields computed meanwhile must use the usual quantity
        self.modified(["qty_returned"])
        return res

    def _get_exchange_qty_to_keep(self, exchanged_moves):
        """Units out for an exchange that stay in the order when the remaining
        quantity is cancelled."""
        self.ensure_one()
        # purchase_stock_ux cancels the pending replacements too, so a return
        # with nothing replaced yet ends up as a plain return
        not_replaced_moves = exchanged_moves.filtered(
            lambda move: "done" not in move.picking_id.return_ids.mapped("state")
        )
        return sum(
            move.product_uom._compute_quantity(move.product_uom_qty, self.product_uom_id)
            for move in not_replaced_moves
        )
