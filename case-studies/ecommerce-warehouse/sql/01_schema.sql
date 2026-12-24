-- Star schema for the e-commerce warehouse.
-- Re-runnable: drops and recreates the dw schema.

DROP SCHEMA IF EXISTS dw CASCADE;
CREATE SCHEMA dw;

CREATE TABLE dw.dim_customer (
    customer_id  serial PRIMARY KEY,
    name         varchar(255) NOT NULL,
    address      varchar(255) NOT NULL,
    city         varchar(100) NOT NULL,
    country      varchar(100) NOT NULL
);

CREATE TABLE dw.dim_product (
    product_id   serial PRIMARY KEY,
    name         varchar(255) NOT NULL,
    description  varchar(255),
    list_price   numeric(10, 2) NOT NULL CHECK (list_price > 0),
    category     varchar(100) NOT NULL
);

CREATE TABLE dw.dim_distributor (
    distributor_id serial PRIMARY KEY,
    name           varchar(255) NOT NULL,
    city           varchar(100) NOT NULL,
    country        varchar(100) NOT NULL
);

-- Date key in yyyymmdd form, so the fact table can be read and partitioned
-- without a join; weekday comes from ISO numbering, not from a padded name.
CREATE TABLE dw.dim_date (
    date_key     integer PRIMARY KEY,
    full_date    date NOT NULL UNIQUE,
    day          smallint NOT NULL,
    month        smallint NOT NULL,
    year         smallint NOT NULL,
    quarter      smallint NOT NULL,
    iso_weekday  smallint NOT NULL CHECK (iso_weekday BETWEEN 1 AND 7),
    weekday_name varchar(10) NOT NULL,
    is_weekend   boolean NOT NULL
);

-- One row per order line. unit_price is the price actually charged
-- (list price minus discount), so revenue can be checked against it.
CREATE TABLE dw.fact_sales (
    sale_id        bigserial PRIMARY KEY,
    customer_id    integer NOT NULL REFERENCES dw.dim_customer,
    product_id     integer NOT NULL REFERENCES dw.dim_product,
    distributor_id integer NOT NULL REFERENCES dw.dim_distributor,
    date_key       integer NOT NULL REFERENCES dw.dim_date,
    quantity       integer NOT NULL CHECK (quantity > 0),
    unit_price     numeric(10, 2) NOT NULL CHECK (unit_price > 0),
    discount       numeric(4, 3) NOT NULL DEFAULT 0 CHECK (discount >= 0 AND discount < 1),
    revenue        numeric(12, 2) NOT NULL,
    freight_cost   numeric(10, 2) NOT NULL CHECK (freight_cost >= 0),
    CHECK (revenue = round(quantity * unit_price, 2))
);
