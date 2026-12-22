##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import api, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    @api.depends("move_ids.picking_id.return_ids.state")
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
