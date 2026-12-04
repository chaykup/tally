# Transactions service

Port **8003**. Owns schema **`sales`**: customers, orders, order_lines, invoices, and
order_status_history (read-only). DB login: `tally_transactions` (role `sales_service`).

Can read the inventory catalog and stock, and can change **only** `inventory.stock.quantity`.
That is exactly what placing an order needs, done in **one transaction**:

1. `set_change_context(session, movement_reason="sale", order_id=order.order_id, user_id=user.user_id)`
2. Lock the stock rows: `select(Stock).where(...).with_for_update()`
3. Decrement `quantity`. The database rejects overselling (`CHECK quantity >= 0`).
4. Insert the order lines with `unit_price` copied from the product, then commit.

Cancelling an order reverses this with `movement_reason="sale_cancelled"`. Status changes
are recorded in `sales.order_status_history` automatically. Pass `user_id` in
`set_change_context` to record who made them.

## Endpoints

All paths start with `/api/v1`. Admins see everything, sales reps see their own customers'
records, and customers see only their own. Anything else returns 404.

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /customers` | Admin, sales | List customers |
| `GET /customers/me` | Customer | The signed-in customer's own profile |
| `GET /customers/{customer_id}` | Signed in | Read one customer |
| `POST /customers` | Admin, sales | Create a customer; `user_id` links their login so they can order |
| `PATCH /customers/{customer_id}` | Admin, sales | Change a customer (only admins can change the rep) |
| `DELETE /customers/{customer_id}` | Admin, sales | Delete a customer with no orders |
| `GET /orders`, `GET /orders/{order_id}` | Signed in | List orders, or read one |
| `POST /orders` | Signed in | Place an order and take the stock |
| `PATCH /orders/{order_id}` | Signed in | Change the delivery address while pending |
| `PATCH /orders/{order_id}/status` | Admin, sales | Confirm a pending order |
| `POST /orders/{order_id}/cancel` | Admin, sales | Cancel an order and return the stock |
| `GET /invoices`, `GET /invoices/{invoice_id}` | Signed in | List invoices (filter by `status`), or read one |
| `POST /invoices` | Admin, sales | Invoice a confirmed order |
| `PATCH /invoices/{invoice_id}` | Admin, sales | Mark an unpaid invoice `paid` or `void` |

Orders are cancelled rather than deleted, so their stock history stays complete. Voiding an
invoice does not reopen or cancel its order.
