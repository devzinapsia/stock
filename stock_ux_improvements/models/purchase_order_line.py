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
        # as returned. A return followed by an exchange is replaced by the
        # vendor: counting it left the quantity as returned forever, and the
        # order as fully received while the replacement was still pending.
        # Returns that have a live (not cancelled) return of their own are
        # therefore not counted; if the replacement is cancelled, the return
        # counts again.
        super()._compute_qty_returned()
        for line in self:
            # same moves as purchase_stock_ux: only the product of the line
            exchanged_moves = line._get_po_line_moves().filtered(
                lambda move: move.state == "done"
                and move.to_refund
                and move._is_purchase_return()
                and move.picking_id.return_ids.filtered(lambda picking: picking.state != "cancel")
            )
            line.qty_returned -= sum(
                move.uom_id._compute_quantity(move.product_uom_qty, line.uom_id)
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
        # the replacements still to come: purchase_stock_ux keeps them open
        pending_moves = self.move_ids.filtered(
            lambda move: move.picking_id in exchanged_moves.picking_id.return_ids
            and move.product_id == self.product_id
            and move.state not in ("done", "cancel")
        )
        return sum(move.uom_id._compute_quantity(move.product_uom_qty, self.uom_id) for move in pending_moves)
