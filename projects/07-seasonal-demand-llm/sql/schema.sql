-- Course schema (Projeto7-01-Tabelas.sql) for DuckDB: SERIAL becomes INTEGER
-- PRIMARY KEY and the AUTHORIZATION clause goes away. Tables, columns and
-- foreign keys are the same.
DROP SCHEMA IF EXISTS projeto7 CASCADE;
CREATE SCHEMA projeto7;

CREATE TABLE projeto7.fornecedores (
    id_fornecedor INTEGER PRIMARY KEY,
    nome_fornecedor VARCHAR NOT NULL,
    nome_contato VARCHAR,
    email_contato VARCHAR
);

CREATE TABLE projeto7.categorias (
    id_categoria INTEGER PRIMARY KEY,
    nome_categoria VARCHAR NOT NULL
);

CREATE TABLE projeto7.produtos (
    id_produto INTEGER PRIMARY KEY,
    nome_produto VARCHAR NOT NULL,
    id_categoria INTEGER REFERENCES projeto7.categorias (id_categoria),
    id_fornecedor INTEGER REFERENCES projeto7.fornecedores (id_fornecedor),
    preco_unitario DECIMAL(10, 2)
);

CREATE TABLE projeto7.clientes (
    id_cliente INTEGER PRIMARY KEY,
    nome_cliente VARCHAR NOT NULL,
    email VARCHAR
);

CREATE TABLE projeto7.vendas (
    id_venda INTEGER PRIMARY KEY,
    id_produto INTEGER NOT NULL REFERENCES projeto7.produtos (id_produto),
    id_cliente INTEGER REFERENCES projeto7.clientes (id_cliente),
    data_venda DATE NOT NULL,
    quantidade_vendida INTEGER NOT NULL,
    total_venda DECIMAL(10, 2) NOT NULL
);

CREATE TABLE projeto7.estoque (
    id_estoque INTEGER PRIMARY KEY,
    id_produto INTEGER NOT NULL REFERENCES projeto7.produtos (id_produto),
    quantidade_em_estoque INTEGER NOT NULL,
    data_ultimo_reabastecimento DATE
);

CREATE TABLE projeto7.sazonalidade (
    id_sazonalidade INTEGER PRIMARY KEY,
    id_produto INTEGER NOT NULL REFERENCES projeto7.produtos (id_produto),
    nome_temporada VARCHAR NOT NULL,
    data_inicio DATE NOT NULL,
    data_fim DATE NOT NULL
);

CREATE TABLE projeto7.forecast (
    id_forecast INTEGER PRIMARY KEY,
    id_produto INTEGER NOT NULL REFERENCES projeto7.produtos (id_produto),
    data_forecast DATE NOT NULL,
    quantidade_forecast INTEGER NOT NULL
);

CREATE TABLE projeto7.reabastecimento (
    id_reabastecimento INTEGER PRIMARY KEY,
    id_produto INTEGER NOT NULL REFERENCES projeto7.produtos (id_produto),
    data_reabastecimento DATE NOT NULL,
    quantidade INTEGER NOT NULL
);

CREATE TABLE projeto7.pedidos (
    id_pedido INTEGER PRIMARY KEY,
    id_fornecedor INTEGER NOT NULL REFERENCES projeto7.fornecedores (id_fornecedor),
    data_pedido DATE NOT NULL,
    id_produto INTEGER NOT NULL REFERENCES projeto7.produtos (id_produto),
    quantidade INTEGER NOT NULL
);
