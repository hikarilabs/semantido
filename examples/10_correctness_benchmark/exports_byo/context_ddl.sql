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