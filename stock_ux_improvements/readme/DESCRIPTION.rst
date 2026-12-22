Esta versión del módulo es para Odoo 20.0.

Mejora de Zinapsia sobre el módulo ``purchase_stock_ux`` de ADHOC: muestra
bien qué falta recibir cuando se devuelve mercadería a un proveedor **para
cambio**.

``purchase_stock_ux`` agrega en las líneas de compra la columna **Devuelto** y
el estado de recepción. Cuenta como devuelto también lo que salió en un
cambio, aunque el proveedor después lo repone. Resultado: la orden figuraba
como recibida por completo mientras la reposición estaba pendiente, y
**Devuelto** no volvía a cero al recibirla.

Este módulo deja de contar como devueltas las devoluciones que tienen una
reposición (cambio) vigente:

* Mientras la reposición está pendiente, la orden muestra la recepción como
  parcial.
* Al recibir la reposición, la orden vuelve a quedar recibida por completo.
* Si la reposición se cancela, la devolución vuelve a contar como devuelta.
* Las devoluciones comunes, sin cambio, siguen contando igual que antes.
* **Cancelar remanente** cancela solo lo que no va a llegar: la unidad en
  cambio sigue en el pedido y se puede facturar cuando llega.

**Diferencias con la versión 19.0:** se quitaron las correcciones al asistente
de devolución, porque Odoo 20.0 ya no tiene ese asistente ni el bloqueo de
``sale_stock_ux``. Por eso el módulo ya no depende de ``sale_stock_ux``.
