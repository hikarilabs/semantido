# Semantic Layer

Machine-readable database schema for natural language queries

## Database Entities (2 tables)

### customers
- **Full Name**: customers
- **Primary Key**: customer_id
- **Description**: Customers who place orders. One row per customer.
- **Synonyms**: client, account holder

#### Columns
- **customer_id** (INTEGER)
  - Column: customer_id
- **region** (VARCHAR)
  - ISO 3166-1 alpha-2 country the customer belongs to.
  - *Examples*: GB, DE, US

---

### orders
- **Full Name**: orders
- **Primary Key**: order_id
- **Description**: Placed orders. One row per order.
- **Business Context**: gross_amount includes tax and shipping; net_amount is the revenue-recognised figure. 'Revenue' means net_amount, never gross_amount.
- **Time Dimension**: placed_at — primary time axis; use for any per-day/month/quarter aggregation
- **Default Filters**: status != 'CANCELLED'

#### Columns
- **order_id** (INTEGER)
  - Column: order_id
- **customer_id** (INTEGER, internal) ForeignKey → customers.customer_id
  - Column: customer_id
- **gross_amount** (DECIMAL)
  - Order total including tax and shipping.
- **net_amount** (DECIMAL)
  - Revenue-recognised amount, excluding tax and shipping.
  - *Synonyms*: revenue, recognised amount
- **status** (VARCHAR)
  - Order lifecycle status.
  - *Examples*: PLACED, SHIPPED, CANCELLED
- **placed_at** (TIMESTAMP)
  - When the order was placed (primary time axis).
  - *Secondary time dimension*

---

## Glossary (1 terms)

- **revenue**: net_amount on orders — excludes tax and shipping, not gross

## Summary
- **Total Tables**: 2
- **Total Columns**: 8
- **Total Relationships**: 0

## Physical DDL

```sql
CREATE TABLE customers (
	customer_id SERIAL NOT NULL, 
	region VARCHAR(2) NOT NULL, 
	PRIMARY KEY (customer_id)
);

CREATE TABLE orders (
	order_id SERIAL NOT NULL, 
	customer_id INTEGER NOT NULL, 
	gross_amount NUMERIC(18, 2) NOT NULL, 
	net_amount NUMERIC(18, 2) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	placed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (order_id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id)
);
```
