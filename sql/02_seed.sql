-- =============================================================================
-- 02_seed.sql
-- Populates the database with sample data: 300 customers, 40 products, 4,000
-- orders and their items (1 to 4 items per order). Run AFTER 01_schema.sql on
-- an empty database: the generators below assume customer and product ids are
-- sequential starting at 1 (nothing was inserted before).
--
-- setseed() makes random() deterministic, so every fresh database gets exactly
-- the same rows (dates stay relative to the load date).
-- =============================================================================

SELECT setseed(0.42);

-- -----------------------------------------------------------------------------
-- CUSTOMERS (300 rows)
-- Combines a random first and last name and uses the row number to guarantee a
-- unique e-mail even when the name combination repeats.
-- -----------------------------------------------------------------------------
INSERT INTO customers (name, email, city, state, signup_date)
SELECT
    full_name,
    lower(regexp_replace(full_name, '\s+', '.', 'g')) || '.' || n || '@email.com',
    city,
    state,
    CURRENT_DATE - (random() * 1000)::int
FROM (
    SELECT
        n,
        (ARRAY['Ana','Bruno','Carla','Daniel','Eduarda','Felipe','Gabriela','Henrique',
               'Isabela','Joao','Karina','Lucas','Mariana','Nicolas','Otavio','Patricia',
               'Rafael','Sabrina','Tiago','Vanessa'])[1 + floor(random() * 20)] || ' ' ||
        (ARRAY['Silva','Souza','Oliveira','Santos','Pereira','Costa','Rodrigues','Almeida',
               'Nascimento','Lima','Araujo','Ferreira','Carvalho','Gomes','Martins','Rocha',
               'Ribeiro','Alves','Monteiro','Cardoso'])[1 + floor(random() * 20)] AS full_name,
        (ARRAY['Sao Paulo','Rio de Janeiro','Belo Horizonte','Curitiba','Porto Alegre',
               'Salvador','Recife','Fortaleza','Brasilia','Campinas'])[1 + floor(random() * 10)] AS city,
        (ARRAY['SP','RJ','MG','PR','RS','BA','PE','CE','DF','SP'])[1 + floor(random() * 10)] AS state
    FROM generate_series(1, 300) AS n
) sub;

-- -----------------------------------------------------------------------------
-- PRODUCTS (40 rows, fixed catalog across 8 categories)
-- An explicit catalog (not randomly generated) keeps names and prices
-- plausible; "random products" tend to look too artificial. Prices in BRL.
-- -----------------------------------------------------------------------------
INSERT INTO products (name, category, unit_price, active) VALUES
    ('Galaxy A54 Smartphone',        'Electronics',       1899.90, TRUE),
    ('Bluetooth Headphones',         'Electronics',        149.90, TRUE),
    ('50" 4K Smart TV',              'Electronics',       2399.00, TRUE),
    ('Portable Speaker',             'Electronics',        229.90, TRUE),
    ('USB-C Fast Charger',           'Electronics',         59.90, TRUE),
    ('15" Laptop i5 8GB',            'Computers',         3299.00, TRUE),
    ('Wireless Mouse',               'Computers',           69.90, TRUE),
    ('Mechanical Keyboard',          'Computers',          279.90, TRUE),
    ('24" Full HD Monitor',          'Computers',          899.00, TRUE),
    ('480GB SSD',                    'Computers',          289.90, TRUE),
    ('Full HD Webcam',               'Computers',          189.90, TRUE),
    ('Wi-Fi 6 Router',               'Computers',          349.90, TRUE),
    ('Electric Pressure Cooker',     'Home & Kitchen',     329.90, TRUE),
    ('Non-Stick Cookware Set',       'Home & Kitchen',     259.90, TRUE),
    ('Blender',                      'Home & Kitchen',     179.90, TRUE),
    ('Coffee Maker',                 'Home & Kitchen',     219.90, TRUE),
    ('4L Air Fryer',                 'Home & Kitchen',     399.90, TRUE),
    ('Stick Vacuum Cleaner',         'Home & Kitchen',     449.90, TRUE),
    ('Towel Set',                    'Home & Kitchen',      99.90, TRUE),
    ('Basic Cotton T-Shirt',         'Fashion',             49.90, TRUE),
    ('Jeans',                        'Fashion',            159.90, TRUE),
    ('Windbreaker Jacket',           'Fashion',            189.90, TRUE),
    ('Casual Sneakers',              'Fashion',            229.90, TRUE),
    ('Printed Dress',                'Fashion',            139.90, TRUE),
    ('Flat Brim Cap',                'Fashion',             59.90, TRUE),
    ('29" Mountain Bike',            'Sports & Outdoors', 1299.00, TRUE),
    ('Official Soccer Ball',         'Sports & Outdoors',  129.90, TRUE),
    ('Yoga Mat',                     'Sports & Outdoors',   79.90, TRUE),
    ('10kg Dumbbell Set',            'Sports & Outdoors',  199.90, TRUE),
    ('4-Person Camping Tent',        'Sports & Outdoors',  459.90, TRUE),
    ('1L Thermal Bottle',            'Sports & Outdoors',   89.90, TRUE),
    ('Best-Selling Novel',           'Books',               44.90, TRUE),
    ('Programming Textbook',         'Books',               99.90, TRUE),
    ('Fantasy Box Set',              'Books',              189.90, TRUE),
    ('Imported Perfume 100ml',       'Beauty',             289.90, TRUE),
    ('Facial Skincare Kit',          'Beauty',             159.90, TRUE),
    ('Hair Dryer',                   'Beauty',             189.90, TRUE),
    ('Articulated Doll',             'Toys',                89.90, TRUE),
    ('Remote Control Car',           'Toys',               179.90, TRUE),
    ('1000-Piece Puzzle',            'Toys',                69.90, TRUE);

-- -----------------------------------------------------------------------------
-- ORDERS (4,000 rows)
-- customer_id drawn between 1 and 300 (the ids just created), dates spread over
-- the last 2 years, status mostly "completed" to mimic a real operation (most
-- orders close; a fraction stays pending or is cancelled).
-- -----------------------------------------------------------------------------
INSERT INTO orders (customer_id, order_date, status)
SELECT
    1 + floor(random() * 300)::int,
    NOW() - (random() * INTERVAL '730 days'),
    CASE
        WHEN random() < 0.92 THEN 'completed'
        WHEN random() < 0.97 THEN 'pending'
        ELSE 'cancelled'
    END
FROM generate_series(1, 4000);

-- -----------------------------------------------------------------------------
-- ORDER_ITEMS (1 to 4 items per order, product_id between 1 and 40)
-- LATERAL generates a random number of items per order; the stored price is
-- copied from the catalog at seed time (it is the "price on the order").
-- The `+ 0 * o.id` correlates the subquery with each order: without a reference
-- to the outer row, PostgreSQL evaluates the LATERAL subquery (and the
-- generate_series arguments) only once, and every order would get the exact same
-- items.
-- -----------------------------------------------------------------------------
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT
    o.id,
    item.product_id,
    item.quantity,
    prod.unit_price
FROM orders o
CROSS JOIN LATERAL (
    SELECT
        1 + floor(random() * 40)::int AS product_id,
        1 + floor(random() * 5)::int  AS quantity
    FROM generate_series(1, 1 + floor(random() * 4)::int + 0 * o.id)
) item
JOIN products prod ON prod.id = item.product_id;

-- Quick volume check (run manually after seeding):
-- SELECT
--     (SELECT COUNT(*) FROM customers)   AS total_customers,
--     (SELECT COUNT(*) FROM products)    AS total_products,
--     (SELECT COUNT(*) FROM orders)      AS total_orders,
--     (SELECT COUNT(*) FROM order_items) AS total_order_items;
