#!/bin/sh
# An example request for every endpoint, in an order that works from top to bottom.
# Start the services, then run:  sh examples/requests.sh
# It can be run repeatedly. It needs curl and python3 (to read IDs out of the responses).
set -eu

AUTH=http://localhost:8001/api/v1
INVENTORY=http://localhost:8002/api/v1
SALES=http://localhost:8003/api/v1
REPORTS=http://localhost:8004/api/v1/reports
RUN=$(date +%s)   # keeps emails and SKUs unique between runs

JSON='Content-Type: application/json'
field() { python3 -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
show() { echo; echo "# $1"; }
# call <description> <curl arguments...>: print the response, and stop if the request failed.
call() { show "$1"; shift; BODY=$(curl -sS --fail-with-body "$@") || { echo "$BODY"; exit 1; }; echo "$BODY"; }

# --- Health -------------------------------------------------------------------
call "Auth health"         http://localhost:8001/health
call "Inventory health"    http://localhost:8002/health
call "Transactions health" http://localhost:8003/health
call "Analytics health"    http://localhost:8004/health

# --- Auth ---------------------------------------------------------------------
call "Log in as admin" "$AUTH/auth/login" -H "$JSON" \
  -d '{"email":"admin@tally.test","password":"password"}'
ADMIN="Authorization: Bearer $(echo "$BODY" | field access_token)"
REFRESH=$(echo "$BODY" | field refresh_token)

call "Refresh the access token" "$AUTH/auth/refresh" -H "$JSON" -d "{\"refresh_token\":\"$REFRESH\"}"

call "Log in as a sales rep" "$AUTH/auth/login" -H "$JSON" \
  -d '{"email":"rep@tally.test","password":"password"}'
REP="Authorization: Bearer $(echo "$BODY" | field access_token)"

call "Register as a customer" "$AUTH/auth/register" -H "$JSON" \
  -d "{\"email\":\"buyer$RUN@example.com\",\"password\":\"first-password-123\"}"
BUYER_ID=$(echo "$BODY" | field user_id)

call "Log in as that customer" "$AUTH/auth/login" -H "$JSON" \
  -d "{\"email\":\"buyer$RUN@example.com\",\"password\":\"first-password-123\"}"
BUYER="Authorization: Bearer $(echo "$BODY" | field access_token)"

call "Read my account" "$AUTH/auth/me" -H "$BUYER"
call "Change my password" -X PATCH "$AUTH/auth/password" -H "$BUYER" -H "$JSON" \
  -d '{"current_password":"first-password-123","new_password":"second-password-456"}'

call "Create a user (admin)" "$AUTH/users" -H "$ADMIN" -H "$JSON" \
  -d "{\"email\":\"staff$RUN@example.com\",\"password\":\"staff-password-123\",\"role\":\"customer\"}"
STAFF_ID=$(echo "$BODY" | field user_id)
call "List users (admin)" "$AUTH/users?limit=5&offset=0" -H "$ADMIN"
call "Read a user (admin)" "$AUTH/users/$STAFF_ID" -H "$ADMIN"
call "Change a user's role (admin)" -X PATCH "$AUTH/users/$STAFF_ID/role" -H "$ADMIN" -H "$JSON" -d '{"role":"sales"}'
call "Delete a user (admin)" -X DELETE "$AUTH/users/$STAFF_ID" -H "$ADMIN"

# --- Inventory ----------------------------------------------------------------
call "Create a product (admin)" "$INVENTORY/products" -H "$ADMIN" -H "$JSON" \
  -d "{\"item_name\":\"Desk lamp\",\"sku\":\"LMP-$RUN\",\"unit_price\":\"25.00\"}"
ITEM_ID=$(echo "$BODY" | field item_id)
call "List products" "$INVENTORY/products?limit=10&offset=0" -H "$BUYER"
call "Read a product" "$INVENTORY/products/$ITEM_ID" -H "$BUYER"
call "Update a product (admin)" -X PATCH "$INVENTORY/products/$ITEM_ID" -H "$ADMIN" -H "$JSON" -d '{"unit_price":"22.50"}'

call "Create a warehouse (admin)" "$INVENTORY/warehouses" -H "$ADMIN" -H "$JSON" \
  -d "{\"warehouse_name\":\"Reno\",\"location_code\":\"RN-$RUN\"}"
WAREHOUSE_ID=$(echo "$BODY" | field warehouse_id)
call "List warehouses" "$INVENTORY/warehouses" -H "$REP"
call "Read a warehouse" "$INVENTORY/warehouses/$WAREHOUSE_ID" -H "$REP"
call "Update a warehouse (admin)" -X PATCH "$INVENTORY/warehouses/$WAREHOUSE_ID" -H "$ADMIN" -H "$JSON" \
  -d '{"warehouse_name":"Reno North"}'
call "Delete an unused warehouse (admin)" -X DELETE "$INVENTORY/warehouses/$WAREHOUSE_ID" -H "$ADMIN"

call "Start stocking the product in Los Angeles (admin)" "$INVENTORY/stock" -H "$ADMIN" -H "$JSON" \
  -d "{\"item_id\":$ITEM_ID,\"warehouse_id\":1,\"quantity\":0,\"reorder_threshold\":5}"
call "Start stocking it in New York (admin)" "$INVENTORY/stock" -H "$ADMIN" -H "$JSON" \
  -d "{\"item_id\":$ITEM_ID,\"warehouse_id\":2}"
call "Receive stock (admin)" "$INVENTORY/stock/receive" -H "$ADMIN" -H "$JSON" \
  -d "{\"item_id\":$ITEM_ID,\"warehouse_id\":1,\"quantity\":50}"
call "Correct a count (admin)" -X PATCH "$INVENTORY/stock/adjust" -H "$ADMIN" -H "$JSON" \
  -d "{\"item_id\":$ITEM_ID,\"warehouse_id\":1,\"quantity\":48}"
call "Transfer stock (admin)" "$INVENTORY/stock/transfer" -H "$ADMIN" -H "$JSON" \
  -d "{\"item_id\":$ITEM_ID,\"from_warehouse_id\":1,\"to_warehouse_id\":2,\"quantity\":8}"
call "Read a product's stock" "$INVENTORY/stock/$ITEM_ID" -H "$REP"

# --- Transactions -------------------------------------------------------------
call "Create a customer profile for the new login (sales)" "$SALES/customers" -H "$REP" -H "$JSON" \
  -d "{\"customer_name\":\"Buyer $RUN\",\"email\":\"buyer$RUN@example.com\",\"user_id\":$BUYER_ID}"
CUSTOMER_ID=$(echo "$BODY" | field customer_id)
call "List customers (sales)" "$SALES/customers?limit=5" -H "$REP"
call "Read my customer profile" "$SALES/customers/me" -H "$BUYER"
call "Read a customer" "$SALES/customers/$CUSTOMER_ID" -H "$REP"
call "Update a customer (sales)" -X PATCH "$SALES/customers/$CUSTOMER_ID" -H "$REP" -H "$JSON" -d '{"phone":"555-0100"}'

ORDER="{\"customer_id\":$CUSTOMER_ID,\"delivery_address\":\"1 Main St\",\"items\":[{\"item_id\":$ITEM_ID,\"warehouse_id\":1,\"quantity\":2}]}"
call "Place an order" "$SALES/orders" -H "$BUYER" -H "$JSON" -d "$ORDER"
ORDER_ID=$(echo "$BODY" | field order_id)
call "List orders" "$SALES/orders?limit=5&offset=0" -H "$BUYER"
call "Read an order" "$SALES/orders/$ORDER_ID" -H "$BUYER"
call "Change a pending order's address" -X PATCH "$SALES/orders/$ORDER_ID" -H "$BUYER" -H "$JSON" \
  -d '{"delivery_address":"2 Main St"}'
call "Confirm an order (sales)" -X PATCH "$SALES/orders/$ORDER_ID/status" -H "$REP" -H "$JSON" -d '{"status":"confirmed"}'

call "Invoice a confirmed order (sales)" "$SALES/invoices" -H "$REP" -H "$JSON" -d "{\"order_id\":$ORDER_ID}"
INVOICE_ID=$(echo "$BODY" | field invoice_id)
call "List unpaid invoices" "$SALES/invoices?status=unpaid" -H "$BUYER"
call "Read an invoice" "$SALES/invoices/$INVOICE_ID" -H "$BUYER"
call "Mark an invoice paid (sales)" -X PATCH "$SALES/invoices/$INVOICE_ID" -H "$REP" -H "$JSON" -d '{"status":"paid"}'

call "Place a second order" "$SALES/orders" -H "$BUYER" -H "$JSON" -d "$ORDER"
call "Cancel it, which returns the stock (sales)" -X POST "$SALES/orders/$(echo "$BODY" | field order_id)/cancel" -H "$REP"

call "Create a customer with no orders (sales)" "$SALES/customers" -H "$REP" -H "$JSON" \
  -d "{\"customer_name\":\"Temporary\",\"email\":\"temp$RUN@example.com\"}"
call "Delete that customer (sales)" -X DELETE "$SALES/customers/$(echo "$BODY" | field customer_id)" -H "$REP"
call "Discontinue a product (admin)" -X DELETE "$INVENTORY/products/$ITEM_ID" -H "$ADMIN"

# --- Analytics (admin and sales) ----------------------------------------------
call "Summary" "$REPORTS/summary" -H "$REP"
call "Revenue by month" "$REPORTS/revenue-by-month?start=2026-01-01" -H "$REP"
call "Top products" "$REPORTS/top-products?sort_by=units&limit=5" -H "$REP"
call "Order lines" "$REPORTS/order-lines?limit=2" -H "$REP"
call "Order pipeline" "$REPORTS/order-pipeline" -H "$REP"
call "Order cycle times" "$REPORTS/order-cycle-times?limit=2" -H "$REP"
call "Order status changes" "$REPORTS/order-status-changes?order_id=$ORDER_ID" -H "$REP"
call "Unpaid invoices" "$REPORTS/unpaid-invoices?overdue_only=true" -H "$REP"
call "Low stock" "$REPORTS/low-stock" -H "$REP"
call "Stock levels" "$REPORTS/stock-levels?item_id=$ITEM_ID" -H "$REP"
call "Stock movements" "$REPORTS/stock-movements?item_id=$ITEM_ID" -H "$REP"

echo; echo "Every request succeeded."
