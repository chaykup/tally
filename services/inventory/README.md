# Inventory service

Port **8002**. Owns schema **`inventory`**: products, warehouses, stock, and stock_movements
(read-only). DB login: `tally_inventory` (role `inventory_service`).

- Products are soft-deleted with `is_active = false`, because order lines keep pointing at them.
- A stock row with movement history can't be deleted. Set its quantity to 0 instead.
- Every change to `stock.quantity` is recorded in `inventory.stock_movements` by a trigger.
  Label each change before you make it:
  `set_change_context(session, movement_reason="receipt" | "adjustment" | "transfer", user_id=...)`.

## Endpoints

All paths start with `/api/v1`. Any signed-in user can read; only admins can make changes.

| Endpoint | Purpose |
|---|---|
| `GET /products`, `GET /products/{item_id}` | List active products, or read one |
| `POST /products` | Create a product |
| `PATCH /products/{item_id}` | Change a product (`is_active: true` brings back a discontinued one) |
| `DELETE /products/{item_id}` | Discontinue a product |
| `GET /warehouses`, `GET /warehouses/{warehouse_id}` | List warehouses, or read one |
| `POST /warehouses` | Create a warehouse |
| `PATCH /warehouses/{warehouse_id}` | Change a warehouse |
| `DELETE /warehouses/{warehouse_id}` | Delete a warehouse that has never held stock |
| `GET /stock/{item_id}` | A product's stock at each warehouse |
| `POST /stock` | Start stocking a product at a warehouse (needed before it can be received or sold) |
| `POST /stock/receive` | Add received units |
| `PATCH /stock/adjust` | Set the counted quantity and, optionally, the reorder threshold |
| `POST /stock/transfer` | Move units between warehouses |
